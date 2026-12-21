// Reference price per symbol, in block RAM: reads take one cycle and return
// the value from before a write in the same cycle (read-first).
module ref_table (
    input  logic        clk,
    input  logic        rst,
    input  logic        wr_en,
    input  logic [7:0]  wr_symbol,
    input  logic [63:0] wr_price,
    input  logic [7:0]  rd_symbol,
    output logic [63:0] rd_price,
    output logic        rd_known
);
    logic [63:0]  prices [256];
    logic [255:0] known;        // separate, so it can be reset

    always_ff @(posedge clk) begin
        rd_price <= prices[rd_symbol];
        rd_known <= known[rd_symbol];
        if (wr_en) prices[wr_symbol] <= wr_price;
        if (rst)        known <= '0;
        else if (wr_en) known[wr_symbol] <= 1'b1;
    end
endmodule
