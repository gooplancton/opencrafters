// The trading signal, as a two-stage pipeline:
//   cycle 0: a message arrives; look up its symbol's reference price
//   cycle 1: compare the quote with it; register the order
module signal_gen (
    input  logic        clk,
    input  logic        rst,
    input  logic        msg_valid,
    input  logic [7:0]  msg_type,
    input  logic [15:0] symbol,
    input  logic [63:0] price_a,
    input  logic [31:0] qty_a,
    input  logic [63:0] price_b,
    input  logic [31:0] qty_b,
    input  logic [15:0] min_edge,
    output logic        order_valid,
    output logic [7:0]  order_side,
    output logic [15:0] order_symbol,
    output logic [63:0] order_price,
    output logic [31:0] order_qty
);
    logic [63:0] theo;
    logic        known;

    ref_table references (
        .clk, .rst,
        .wr_en(msg_valid && msg_type == "R"), .wr_symbol(symbol[7:0]), .wr_price(price_a),
        .rd_symbol(symbol[7:0]), .rd_price(theo), .rd_known(known)
    );

    // Pipeline register: the quote waits one cycle for the lookup.
    logic        quote;
    logic [15:0] q_symbol;
    logic [63:0] bid_price, ask_price;
    logic [31:0] bid_qty, ask_qty;

    wire signed [64:0] edge_wide = {49'd0, min_edge};
    wire buy  = ask_qty != 0 && $signed({1'b0, ask_price}) <= $signed({1'b0, theo}) - edge_wide;
    wire sell = bid_qty != 0 && $signed({1'b0, bid_price}) >= $signed({1'b0, theo}) + edge_wide;

    always_ff @(posedge clk) begin
        quote       <= !rst && msg_valid && msg_type == "Q";
        q_symbol    <= symbol;
        bid_price   <= price_a;
        bid_qty     <= qty_a;
        ask_price   <= price_b;
        ask_qty     <= qty_b;

        order_valid <= 1'b0;
        if (!rst && quote && known && (buy || sell)) begin
            order_valid  <= 1'b1;
            order_side   <= buy ? "B" : "S";
            order_symbol <= q_symbol;
            order_price  <= buy ? ask_price : bid_price;
            order_qty    <= buy ? ask_qty : bid_qty;
        end
    end
endmodule
