// The single-cycle CPU: every instruction takes exactly one clock cycle.
module cpu (
    input  logic        clk,
    input  logic        rst,
    output logic [31:0] imem_addr,
    input  logic [31:0] imem_rdata,
    output logic [31:0] dmem_addr,
    output logic [31:0] dmem_wdata,
    output logic [3:0]  dmem_wmask,
    input  logic [31:0] dmem_rdata,
    output logic        retire_valid,
    output logic [31:0] retire_pc,
    output logic [4:0]  retire_rd,
    output logic [31:0] retire_wdata,
    output logic        halted
);
    logic [31:0] pc, next_pc, instr, imm, rs1_data, rs2_data, a, b, result, load_value, wb_value;
    logic [3:0]  alu_op, wmask;
    logic        alu_a_pc, alu_a_zero, alu_b_imm, writes_rd, is_load, is_store, is_branch, is_jump, is_ecall, taken, running;

    // Fetch
    assign imem_addr = pc;
    assign instr     = imem_rdata;
    assign running   = !rst && !halted;

    // Decode
    decoder decode (.instr, .alu_op, .alu_a_pc, .alu_a_zero, .alu_b_imm, .uses_rs1(), .uses_rs2(), .writes_rd,
                    .is_load, .is_store, .is_branch, .is_jump, .is_ecall);
    imm_gen immediates (.instr, .imm);
    regfile rf (.clk, .rs1(instr[19:15]), .rs2(instr[24:20]), .we(running && writes_rd),
                       .rd(instr[11:7]), .wdata(wb_value), .rs1_data, .rs2_data);

    // Execute: the ALU also computes addresses and jump targets
    assign a = alu_a_zero ? 32'd0 : alu_a_pc ? pc : rs1_data;
    assign b = alu_b_imm ? imm : rs2_data;
    alu main_alu (.a, .b, .op(alu_op), .result);
    branch_unit branches (.funct3(instr[14:12]), .a(rs1_data), .b(rs2_data), .taken);
    assign next_pc = is_jump || (is_branch && taken) ? {result[31:1], 1'b0} : pc + 32'd4;

    // Memory
    load_store lanes (.funct3(instr[14:12]), .offset(result[1:0]), .store_value(rs2_data), .mem_rdata(dmem_rdata),
                      .mem_wdata(dmem_wdata), .mem_wmask(wmask), .load_value);
    assign dmem_addr  = result;
    assign dmem_wmask = running && is_store ? wmask : 4'd0;

    // Write back
    assign wb_value     = is_load ? load_value : is_jump ? pc + 32'd4 : result;
    assign retire_valid = running;
    assign retire_pc    = pc;
    assign retire_rd    = writes_rd ? instr[11:7] : 5'd0;
    assign retire_wdata = wb_value;

    always_ff @(posedge clk) begin
        if (rst) begin
            pc     <= 32'd0;
            halted <= 1'b0;
        end else if (!halted) begin
            pc     <= next_pc;
            halted <= is_ecall;
        end
    end
endmodule
