// Control signals for an instruction, shared by both CPUs.
module decoder (
    /* verilator lint_off UNUSEDSIGNAL */
    input  logic [31:0] instr,
    /* verilator lint_on UNUSEDSIGNAL */
    output logic [3:0]  alu_op,
    output logic        alu_a_pc,    // operand a is the pc instead of rs1
    output logic        alu_a_zero,  // operand a is 0 instead of rs1
    output logic        alu_b_imm,   // operand b is the immediate instead of rs2
    output logic        uses_rs1,
    output logic        uses_rs2,
    output logic        writes_rd,
    output logic        is_load,
    output logic        is_store,
    output logic        is_branch,
    output logic        is_jump,     // jal or jalr: the ALU computes the target
    output logic        is_ecall
);
    logic lui, auipc, jal, jalr, op_imm, op;
    always_comb begin
        lui       = instr[6:0] == 7'b0110111;
        auipc     = instr[6:0] == 7'b0010111;
        jal       = instr[6:0] == 7'b1101111;
        jalr      = instr[6:0] == 7'b1100111;
        op_imm    = instr[6:0] == 7'b0010011;
        op        = instr[6:0] == 7'b0110011;
        is_load   = instr[6:0] == 7'b0000011;
        is_store  = instr[6:0] == 7'b0100011;
        is_branch = instr[6:0] == 7'b1100011;
        is_ecall  = instr == 32'h00000073;
        is_jump   = jal || jalr;

        // Everything except OP and OP-IMM adds. In OP-IMM, instr[30] belongs
        // to the immediate unless the instruction is a shift.
        alu_op = 4'b0000;
        if (op) alu_op = {instr[30], instr[14:12]};
        else if (op_imm) alu_op = {instr[30] && instr[14:12] == 3'b101, instr[14:12]};

        alu_a_pc   = auipc || jal || is_branch;
        alu_a_zero = lui;
        alu_b_imm  = !op;
        uses_rs1   = jalr || op_imm || op || is_load || is_store || is_branch;
        uses_rs2   = op || is_store || is_branch;
        writes_rd  = (lui || auipc || is_jump || op_imm || op || is_load) && instr[11:7] != 5'd0;
    end
endmodule
