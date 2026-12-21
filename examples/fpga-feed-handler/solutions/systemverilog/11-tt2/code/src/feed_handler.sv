// Raw Ethernet in, orders out: filter -> sequence check -> parse -> signal.
module feed_handler (
    input  logic        clk,
    input  logic        rst,
    input  logic        in_valid,
    input  logic [7:0]  in_data,
    input  logic        in_last,
    input  logic [15:0] port,
    input  logic [15:0] min_edge,
    output logic        order_valid,
    output logic [7:0]  order_side,
    output logic [15:0] order_symbol,
    output logic [63:0] order_price,
    output logic [31:0] order_qty
);
    logic        p_valid, p_last;
    logic [7:0]  p_data;
    udp_filter filter (.clk, .rst, .in_valid, .in_data, .in_last, .port,
                       .out_valid(p_valid), .out_data(p_data), .out_last(p_last));

    // Drop stale packets: a sequence number that isn't higher than the last one.
    logic        seq_valid, accept, have_last;
    logic [63:0] seq, last_seq;
    seq_tracker tracker (.clk, .rst, .in_valid(p_valid), .in_data(p_data), .in_last(p_last),
                          .seq_valid, .seq, .gap());
    always_ff @(posedge clk) begin
        if (rst) begin
            have_last <= 1'b0;
            accept    <= 1'b0;
        end else if (seq_valid) begin
            accept <= !have_last || seq > last_seq;
            if (!have_last || seq > last_seq) begin
                last_seq  <= seq;
                have_last <= 1'b1;
            end
        end
    end

    logic        msg_valid;
    logic [7:0]  msg_type;
    logic [15:0] symbol;
    logic [63:0] price_a, price_b;
    logic [31:0] qty_a, qty_b;
    msg_parser parser (.clk, .rst, .in_valid(p_valid), .in_data(p_data), .in_last(p_last),
                       .msg_valid, .msg_type, .symbol, .price_a, .qty_a, .price_b, .qty_b);

    signal_gen signal (.clk, .rst, .msg_valid(msg_valid && accept), .msg_type, .symbol,
                       .price_a, .qty_a, .price_b, .qty_b, .min_edge,
                       .order_valid, .order_side, .order_symbol, .order_price, .order_qty);
endmodule
