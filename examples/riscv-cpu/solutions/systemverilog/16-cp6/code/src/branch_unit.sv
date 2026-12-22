// Whether a conditional branch is taken.
module branch_unit (
    input  logic [2:0]  funct3,
    input  logic [31:0] a,
    input  logic [31:0] b,
    output logic        taken
);
    logic condition;
    always_comb begin
        case (funct3[2:1])
            2'b10:   condition = $signed(a) < $signed(b);
            2'b11:   condition = a < b;
            default: condition = a == b;
        endcase
        taken = condition ^ funct3[0];  // bne, bge and bgeu are the opposites
    end
endmodule
