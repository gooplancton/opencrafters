// 32 registers: two combinational read ports, one synchronous write port.
module regfile (
    input  logic        clk,
    input  logic [4:0]  rs1,
    input  logic [4:0]  rs2,
    input  logic        we,
    input  logic [4:0]  rd,
    input  logic [31:0] wdata,
    output logic [31:0] rs1_data,
    output logic [31:0] rs2_data
);
    logic [31:0] registers [32];
    always_ff @(posedge clk) if (we) registers[rd] <= wdata;
    assign rs1_data = rs1 == 5'd0 ? 32'd0 : registers[rs1];
    assign rs2_data = rs2 == 5'd0 ? 32'd0 : registers[rs2];
endmodule
