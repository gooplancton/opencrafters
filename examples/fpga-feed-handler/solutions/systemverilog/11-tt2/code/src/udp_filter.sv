// Forwards the UDP payload of IPv4/UDP packets sent to `port`, and drops
// everything else, including Ethernet padding.
module udp_filter (
    input  logic        clk,
    input  logic        rst,
    input  logic        in_valid,
    input  logic [7:0]  in_data,
    input  logic        in_last,
    input  logic [15:0] port,
    output logic        out_valid,
    output logic [7:0]  out_data,
    output logic        out_last
);
    logic [15:0] ethertype, dst_port, udp_len, index;
    logic [7:0]  ip_proto;

    header_parser header (
        .clk, .rst, .in_valid, .in_data, .in_last,
        .hdr_valid(), .ethertype, .ip_proto, .dst_port, .udp_len
    );

    wire        wanted  = ethertype == 16'h0800 && ip_proto == 8'd17 && dst_port == port;
    wire [15:0] offset  = index - 16'd42;      // position in the payload
    wire [15:0] length  = udp_len - 16'd8;     // payload length, without padding

    always_ff @(posedge clk) begin
        out_valid <= 1'b0;
        out_last  <= 1'b0;
        if (rst) begin
            index <= '0;
        end else if (in_valid) begin
            index <= in_last ? 16'd0 : index + 16'd1;
            if (index >= 16'd42 && wanted && offset < length) begin
                out_valid <= 1'b1;
                out_data  <= in_data;
                out_last  <= offset == length - 16'd1;
            end
        end
    end
endmodule
