// The five-stage pipeline: fetch, decode, execute, memory, write back.
//
// Signals are prefixed with the stage they belong to. Data hazards are solved
// by forwarding into execute (and stalling after loads), control hazards by
// predicting the next pc in fetch and checking it in execute.
module cpu_pipelined (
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
    output logic [31:0] retire_wdata
);
    logic stall;                  // decode waits for a load
    logic redirect;               // execute found out that fetch went the wrong way
    logic [31:0] ex_next_pc;      // and this is where it should have gone

    // ---- Fetch
    logic [31:0] if_pc, if_next_pc, predict_target;
    logic        predict_taken;
    assign imem_addr  = if_pc;
    assign if_next_pc = predict_taken ? predict_target : if_pc + 32'd4;
    always_ff @(posedge clk) begin
        if (rst) if_pc <= 32'd0;
        else if (redirect) if_pc <= ex_next_pc;
        else if (!stall) if_pc <= if_next_pc;
    end

    logic        id_valid;
    logic [31:0] id_pc, id_instr, id_predicted;
    always_ff @(posedge clk) begin
        if (rst || redirect) id_valid <= 1'b0;
        else if (!stall) id_valid <= 1'b1;
        if (!stall) begin
            id_pc        <= if_pc;
            id_instr     <= imem_rdata;
            id_predicted <= if_next_pc;
        end
    end

    // ---- Decode
    logic [3:0]  id_alu_op;
    logic        id_a_pc, id_a_zero, id_b_imm, id_uses_rs1, id_uses_rs2, id_writes_rd, id_load, id_store, id_branch, id_jump;
    logic [4:0]  id_rs1, id_rs2;
    logic [31:0] id_imm, rf_rs1, rf_rs2, id_rs1_data, id_rs2_data;
    assign id_rs1 = id_instr[19:15];
    assign id_rs2 = id_instr[24:20];
    decoder decode (.instr(id_instr), .alu_op(id_alu_op), .alu_a_pc(id_a_pc), .alu_a_zero(id_a_zero), .alu_b_imm(id_b_imm),
                    .uses_rs1(id_uses_rs1), .uses_rs2(id_uses_rs2), .writes_rd(id_writes_rd),
                    .is_load(id_load), .is_store(id_store), .is_branch(id_branch), .is_jump(id_jump), .is_ecall());
    imm_gen immediates (.instr(id_instr), .imm(id_imm));
    regfile rf (.clk, .rs1(id_rs1), .rs2(id_rs2), .we(wb_writes), .rd(wb_rd), .wdata(wb_value),
                       .rs1_data(rf_rs1), .rs2_data(rf_rs2));
    // The register being written this cycle isn't in the register file yet.
    assign id_rs1_data = wb_writes && wb_rd == id_rs1 ? wb_value : rf_rs1;
    assign id_rs2_data = wb_writes && wb_rd == id_rs2 ? wb_value : rf_rs2;
    assign stall = id_valid && ex_valid && ex_load && ex_writes_rd
                   && ((id_uses_rs1 && ex_rd == id_rs1) || (id_uses_rs2 && ex_rd == id_rs2));

    logic        ex_valid, ex_a_pc, ex_a_zero, ex_b_imm, ex_writes_rd, ex_load, ex_store, ex_branch, ex_jump;
    logic [3:0]  ex_alu_op;
    logic [2:0]  ex_funct3;
    logic [4:0]  ex_rs1, ex_rs2, ex_rd;
    logic [31:0] ex_pc, ex_predicted, ex_imm, ex_rs1_data, ex_rs2_data;
    always_ff @(posedge clk) begin
        ex_valid     <= !rst && id_valid && !stall && !redirect;
        ex_a_pc      <= id_a_pc;
        ex_a_zero    <= id_a_zero;
        ex_b_imm     <= id_b_imm;
        ex_writes_rd <= id_writes_rd;
        ex_load      <= id_load;
        ex_store     <= id_store;
        ex_branch    <= id_branch;
        ex_jump      <= id_jump;
        ex_alu_op    <= id_alu_op;
        ex_funct3    <= id_instr[14:12];
        ex_rs1       <= id_rs1;
        ex_rs2       <= id_rs2;
        ex_rd        <= id_instr[11:7];
        ex_pc        <= id_pc;
        ex_predicted <= id_predicted;
        ex_imm       <= id_imm;
        ex_rs1_data  <= id_rs1_data;
        ex_rs2_data  <= id_rs2_data;
    end

    // ---- Execute
    logic [31:0] ex_a, ex_b, ex_result, ex_value;
    logic        ex_condition, ex_taken;
    always_comb begin
        // The youngest value wins: memory before write back.
        ex_a = ex_rs1_data;
        if (mem_writes && mem_rd == ex_rs1) ex_a = mem_value;
        else if (wb_writes && wb_rd == ex_rs1) ex_a = wb_value;
        ex_b = ex_rs2_data;
        if (mem_writes && mem_rd == ex_rs2) ex_b = mem_value;
        else if (wb_writes && wb_rd == ex_rs2) ex_b = wb_value;
    end
    alu main_alu (.a(ex_a_zero ? 32'd0 : ex_a_pc ? ex_pc : ex_a), .b(ex_b_imm ? ex_imm : ex_b), .op(ex_alu_op), .result(ex_result));
    branch_unit branches (.funct3(ex_funct3), .a(ex_a), .b(ex_b), .taken(ex_condition));
    assign ex_taken   = ex_jump || (ex_branch && ex_condition);
    assign ex_next_pc = ex_taken ? {ex_result[31:1], 1'b0} : ex_pc + 32'd4;
    assign ex_value   = ex_jump ? ex_pc + 32'd4 : ex_result;
    assign redirect   = ex_valid && ex_next_pc != ex_predicted;

    branch_predictor predictor (.clk, .rst, .pc(if_pc), .predict_taken, .predict_target,
                                .update_valid(ex_valid && (ex_jump || ex_branch)), .update_pc(ex_pc),
                                .update_taken(ex_taken), .update_target(ex_next_pc));

    logic        mem_valid, mem_writes_rd, mem_load, mem_store;
    logic [2:0]  mem_funct3;
    logic [4:0]  mem_rd;
    logic [31:0] mem_pc, mem_value, mem_rs2_data;
    always_ff @(posedge clk) begin
        mem_valid     <= !rst && ex_valid;
        mem_writes_rd <= ex_writes_rd;
        mem_load      <= ex_load;
        mem_store     <= ex_store;
        mem_funct3    <= ex_funct3;
        mem_rd        <= ex_rd;
        mem_pc        <= ex_pc;
        mem_value     <= ex_value;
        mem_rs2_data  <= ex_b;
    end

    // ---- Memory
    logic [31:0] mem_load_value;
    logic [3:0]  mem_wmask;
    logic        mem_writes;
    assign mem_writes = mem_valid && mem_writes_rd;
    assign dmem_addr  = mem_value;
    assign dmem_wmask = mem_valid && mem_store ? mem_wmask : 4'd0;
    load_store lanes (.funct3(mem_funct3), .offset(mem_value[1:0]), .store_value(mem_rs2_data), .mem_rdata(dmem_rdata),
                      .mem_wdata(dmem_wdata), .mem_wmask, .load_value(mem_load_value));

    logic        wb_valid, wb_writes_rd;
    logic [4:0]  wb_rd;
    logic [31:0] wb_pc, wb_value;
    always_ff @(posedge clk) begin
        wb_valid     <= !rst && mem_valid;
        wb_writes_rd <= mem_writes_rd;
        wb_rd        <= mem_rd;
        wb_pc        <= mem_pc;
        wb_value     <= mem_load ? mem_load_value : mem_value;
    end

    // ---- Write back
    logic wb_writes;
    assign wb_writes    = wb_valid && wb_writes_rd;
    assign retire_valid = wb_valid;
    assign retire_pc    = wb_pc;
    assign retire_rd    = wb_writes_rd ? wb_rd : 5'd0;
    assign retire_wdata = wb_value;
endmodule
