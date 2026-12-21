// Counts the bytes and packets of a byte stream.
module stream_counter (
    input  logic        clk,
    input  logic        rst,
    input  logic        in_valid,
    input  logic [7:0]  in_data,
    input  logic        in_last,
    output logic [15:0] packets,
    output logic [31:0] bytes
);
    always_ff @(posedge clk) begin
        if (rst) begin
            packets <= '0;
            bytes   <= '0;
        end else if (in_valid) begin
            bytes <= bytes + 32'd1;
            if (in_last) packets <= packets + 16'd1;
        end
    end
endmodule
