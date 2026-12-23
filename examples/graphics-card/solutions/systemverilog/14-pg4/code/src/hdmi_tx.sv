// The whole link: three data channels and a clock.
module hdmi_tx (
    input  logic       clk_pixel,
    input  logic       clk_bit,
    input  logic       rst,
    input  logic [7:0] r,
    input  logic [7:0] g,
    input  logic [7:0] b,
    input  logic       hsync,
    input  logic       vsync,
    input  logic       visible,
    output logic [2:0] tmds,
    output logic       tmds_clk
);
    logic [9:0] blue, green, red;
    tmds_encoder encode_blue (.clk(clk_pixel), .rst, .visible, .control({vsync, hsync}), .data(b), .word(blue));
    tmds_encoder encode_green (.clk(clk_pixel), .rst, .visible, .control(2'b00), .data(g), .word(green));
    tmds_encoder encode_red (.clk(clk_pixel), .rst, .visible, .control(2'b00), .data(r), .word(red));

    serializer send_blue (.clk(clk_bit), .rst, .word(blue), .serial(tmds[0]));
    serializer send_green (.clk(clk_bit), .rst, .word(green), .serial(tmds[1]));
    serializer send_red (.clk(clk_bit), .rst, .word(red), .serial(tmds[2]));
    serializer send_clock (.clk(clk_bit), .rst, .word(10'b0000011111), .serial(tmds_clk));
endmodule
