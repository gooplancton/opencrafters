// Extracts header fields at fixed offsets: Ethernet (14 bytes, no VLAN tag),
// IPv4 (20 bytes, no options) and UDP (8 bytes).
module header_parser (
    input  logic        clk,
    input  logic        rst,
    input  logic        in_valid,
    input  logic [7:0]  in_data,
    input  logic        in_last,
    output logic        hdr_valid,
    output logic [15:0] ethertype,
    output logic [7:0]  ip_proto,
    output logic [15:0] dst_port,
    output logic [15:0] udp_len
);
    logic [15:0] index; // position of the current byte in its packet

    always_ff @(posedge clk) begin
        hdr_valid <= 1'b0;
        if (rst) begin
            index <= '0;
        end else if (in_valid) begin
            index <= in_last ? 16'd0 : index + 16'd1;
            case (index)
                12: ethertype[15:8] <= in_data;   // network byte order: big-endian
                13: ethertype[7:0]  <= in_data;
                23: ip_proto        <= in_data;
                36: dst_port[15:8]  <= in_data;
                37: dst_port[7:0]   <= in_data;
                38: udp_len[15:8]   <= in_data;
                39: udp_len[7:0]    <= in_data;
                41: hdr_valid       <= 1'b1;
                default: ;
            endcase
        end
    end
endmodule
