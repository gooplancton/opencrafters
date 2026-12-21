// Serializes orders into 24-byte messages, one byte per cycle:
//   'O', client_order_id u64, symbol u16, side u8, price i64, qty u32 (little-endian)
module order_encoder (
    input  logic        clk,
    input  logic        rst,
    input  logic        order_valid,
    input  logic [7:0]  order_side,
    input  logic [15:0] order_symbol,
    input  logic [63:0] order_price,
    input  logic [31:0] order_qty,
    output logic        out_valid,
    output logic [7:0]  out_data,
    output logic        out_last
);
    logic [191:0] message;    // byte 0 in bits 7:0
    logic [4:0]   remaining;
    logic [63:0]  next_id;

    assign out_valid = remaining != 5'd0;
    assign out_data  = message[7:0];
    assign out_last  = remaining == 5'd1;

    always_ff @(posedge clk) begin
        if (rst) begin
            remaining <= '0;
            next_id   <= 64'd1;
        end else if (order_valid) begin
            message   <= {order_qty, order_price, order_side, order_symbol, next_id, 8'h4F /* 'O' */};
            remaining <= 5'd24;
            next_id   <= next_id + 64'd1;
        end else if (remaining != 5'd0) begin
            message   <= message >> 8;
            remaining <= remaining - 5'd1;
        end
    end
endmodule
