// Wire to wire: raw Ethernet in, order messages out.
module tick_to_trade (
    input  logic        clk,
    input  logic        rst,
    input  logic        in_valid,
    input  logic [7:0]  in_data,
    input  logic        in_last,
    input  logic [15:0] port,
    input  logic [15:0] min_edge,
    output logic        out_valid,
    output logic [7:0]  out_data,
    output logic        out_last
);
    logic        order_valid;
    logic [7:0]  order_side;
    logic [15:0] order_symbol;
    logic [63:0] order_price;
    logic [31:0] order_qty;

    feed_handler handler (.clk, .rst, .in_valid, .in_data, .in_last, .port, .min_edge,
                          .order_valid, .order_side, .order_symbol, .order_price, .order_qty);
    order_encoder encoder (.clk, .rst, .order_valid, .order_side, .order_symbol, .order_price, .order_qty,
                           .out_valid, .out_data, .out_last);
endmodule
