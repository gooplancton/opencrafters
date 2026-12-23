// The first complete picture: color bars with an orange box in front.
module test_card (
    input  logic       clk,
    input  logic       rst,
    output logic [7:0] r,
    output logic [7:0] g,
    output logic [7:0] b,
    output logic       hsync,
    output logic       vsync,
    output logic       visible
);
    logic [9:0] x, y;
    logic [7:0] bar_r, bar_g, bar_b;
    logic hit;

    video_timing timing (.*);
    color_bars bars (.x, .r(bar_r), .g(bar_g), .b(bar_b));
    moving_box box (.frame(x == 0 && y == 480), .*);

    always_comb begin
        if (!visible) {r, g, b} = 24'h000000;
        else if (hit) {r, g, b} = 24'hff8000;
        else {r, g, b} = {bar_r, bar_g, bar_b};
    end
endmodule
