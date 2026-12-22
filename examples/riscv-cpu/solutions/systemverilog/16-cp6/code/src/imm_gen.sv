// The sign-extended immediate of an instruction, for every format.
module imm_gen (
    /* verilator lint_off UNUSEDSIGNAL */
    input  logic [31:0] instr,   // instr[1:0] is always 11
    /* verilator lint_on UNUSEDSIGNAL */
    output logic [31:0] imm
);
    always_comb begin
        case (instr[6:2])
            5'b01000:           imm = {{20{instr[31]}}, instr[31:25], instr[11:7]};                                // S
            5'b11000:           imm = {{19{instr[31]}}, instr[31], instr[7], instr[30:25], instr[11:8], 1'b0};     // B
            5'b01101, 5'b00101: imm = {instr[31:12], 12'd0};                                                       // U
            5'b11011:           imm = {{11{instr[31]}}, instr[31], instr[19:12], instr[20], instr[30:21], 1'b0};   // J
            default:            imm = {{20{instr[31]}}, instr[31:20]};                                             // I
        endcase
    end
endmodule
