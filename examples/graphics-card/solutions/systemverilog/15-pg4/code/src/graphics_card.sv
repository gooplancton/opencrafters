// The finished card: Pong on an HDMI monitor.
module graphics_card (
    input  logic        clk_pixel,
    input  logic        clk_bit,
    input  logic        rst,
    input  logic [3:0]  buttons,
    output logic [10:0] font_addr,
    input  logic [7:0]  font_row,
    output logic [2:0]  tmds,
    output logic        tmds_clk
);
    logic [9:0] x, y;
    logic hsync, vsync, visible, pixel;
    logic [7:0] shade;

    video_timing timing (.clk(clk_pixel), .*);
    pong game (.clk(clk_pixel), .frame(x == 0 && y == 480), .*);
    assign shade = visible && pixel ? 8'hff : 8'h00;
    hdmi_tx link (.r(shade), .g(shade), .b(shade), .*);
endmodule
