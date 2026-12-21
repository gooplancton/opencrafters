// Stage 1: counts the bytes and packets of a byte stream.
//
// Each later stage adds a module. Put each one in its own file in src/,
// named after the module (src/header_parser.sv, src/udp_filter.sv, ...).
module stream_counter (
    input  logic        clk,
    input  logic        rst,
    input  logic        in_valid,   // a byte is present this cycle
    input  logic [7:0]  in_data,    // the byte
    input  logic        in_last,    // it's the last byte of its packet
    output logic [15:0] packets,
    output logic [31:0] bytes
);
    // Uncomment the code below to pass the first stage
    // always_ff @(posedge clk) begin
    //     if (rst) begin
    //         packets <= '0;
    //         bytes   <= '0;
    //     end else if (in_valid) begin
    //         bytes <= bytes + 32'd1;
    //         if (in_last) packets <= packets + 16'd1;
    //     end
    // end
endmodule
