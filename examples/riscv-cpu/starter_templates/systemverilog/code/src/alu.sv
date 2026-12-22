// Stage 1: the arithmetic logic unit.
//
// Each later stage adds a module. Put each one in its own file in src/,
// named after the module (src/regfile.sv, src/imm_gen.sv, ...).
module alu (
    input  logic [31:0] a,
    input  logic [31:0] b,
    input  logic [3:0]  op,
    output logic [31:0] result
);
    // Uncomment the code below to pass the first stage
    // always_comb begin
    //     case (op)
    //         4'b0000: result = a + b;                              // ADD
    //         4'b1000: result = a - b;                              // SUB
    //         4'b0001: result = a << b[4:0];                        // SLL
    //         4'b0010: result = {31'd0, $signed(a) < $signed(b)};   // SLT
    //         4'b0011: result = {31'd0, a < b};                     // SLTU
    //         4'b0100: result = a ^ b;                              // XOR
    //         4'b0101: result = a >> b[4:0];                        // SRL
    //         4'b1101: result = $signed(a) >>> b[4:0];              // SRA
    //         4'b0110: result = a | b;                              // OR
    //         4'b0111: result = a & b;                              // AND
    //         default: result = 32'd0;
    //     endcase
    // end
endmodule
