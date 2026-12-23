// Stage 1: which pixel is being drawn?
//
// Each later stage adds a module. Put each one in its own file in src/,
// named after the module (src/color_bars.sv, src/moving_box.sv, ...).
module video_timing (
    input  logic       clk,
    input  logic       rst,
    output logic [9:0] x,
    output logic [9:0] y
);
    // Uncomment the code below to pass the first stage
    // always_ff @(posedge clk) begin
    //     if (rst) begin
    //         x <= 0;
    //         y <= 0;
    //     end else if (x == 799) begin
    //         // The end of a line: go to the start of the next one, or back to the top
    //         x <= 0;
    //         y <= y == 524 ? 10'd0 : y + 1;
    //     end else begin
    //         x <= x + 1;
    //     end
    // end
endmodule
