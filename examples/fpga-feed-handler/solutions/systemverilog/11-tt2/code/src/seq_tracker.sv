// Decodes the little-endian sequence number at the start of each feed packet.
module seq_tracker (
    input  logic        clk,
    input  logic        rst,
    input  logic        in_valid,
    input  logic [7:0]  in_data,
    input  logic        in_last,
    output logic        seq_valid,
    output logic [63:0] seq,
    output logic        gap
);
    logic [15:0] index;
    logic [63:0] previous;
    logic        have_previous;
    wire  [63:0] assembled = {in_data, seq[63:8]}; // little-endian: each byte enters at the top

    always_ff @(posedge clk) begin
        seq_valid <= 1'b0;
        if (rst) begin
            index <= '0;
            have_previous <= 1'b0;
        end else if (in_valid) begin
            index <= in_last ? 16'd0 : index + 16'd1;
            if (index < 16'd8) seq <= assembled;
            if (index == 16'd7) begin
                seq_valid     <= 1'b1;
                gap           <= have_previous && assembled != previous + 64'd1;
                previous      <= assembled;
                have_previous <= 1'b1;
            end
        end
    end
endmodule
