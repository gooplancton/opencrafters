// Decodes the messages that follow the 16-byte feed packet header:
//   'R' (11 bytes): symbol u16, price i64
//   'Q' (27 bytes): symbol u16, bid_price i64, bid_qty u32, ask_price i64, ask_qty u32
module msg_parser (
    input  logic        clk,
    input  logic        rst,
    input  logic        in_valid,
    input  logic [7:0]  in_data,
    input  logic        in_last,
    output logic        msg_valid,
    output logic [7:0]  msg_type,
    output logic [15:0] symbol,
    output logic [63:0] price_a,
    output logic [31:0] qty_a,
    output logic [63:0] price_b,
    output logic [31:0] qty_b
);
    logic [15:0] index;     // position in the packet
    logic [4:0]  position;  // position in the current message
    logic [4:0]  length;

    wire in_messages = index >= 16'd16;
    wire [4:0] current_length = position == 5'd0 ? (in_data == "R" ? 5'd11 : 5'd27) : length;

    always_ff @(posedge clk) begin
        msg_valid <= 1'b0;
        if (rst) begin
            index    <= '0;
            position <= '0;
        end else if (in_valid) begin
            index <= in_last ? 16'd0 : index + 16'd1;
            if (in_last) position <= '0;
            if (in_messages) begin
                // Little-endian fields: shift each byte in at the top.
                if (position == 5'd0) begin
                    msg_type <= in_data;
                    length   <= current_length;
                end
                if (position >= 5'd1 && position <= 5'd2)   symbol  <= {in_data, symbol[15:8]};
                if (position >= 5'd3 && position <= 5'd10)  price_a <= {in_data, price_a[63:8]};
                if (position >= 5'd11 && position <= 5'd14) qty_a   <= {in_data, qty_a[31:8]};
                if (position >= 5'd15 && position <= 5'd22) price_b <= {in_data, price_b[63:8]};
                if (position >= 5'd23 && position <= 5'd26) qty_b   <= {in_data, qty_b[31:8]};
                if (position == current_length - 5'd1) begin
                    msg_valid <= 1'b1;
                    if (!in_last) position <= '0;
                end else if (!in_last) begin
                    position <= position + 5'd1;
                end
            end
        end
    end
endmodule
