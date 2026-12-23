// 80x60 characters of 8x8 pixels.
module text_layer (
    input  logic [9:0]  x,
    input  logic [9:0]  y,
    output logic [12:0] char_addr,
    input  logic [7:0]  char_code,
    output logic [10:0] font_addr,
    input  logic [7:0]  font_row,
    output logic        pixel
);
    assign char_addr = {6'd0, y[9:3]} * 13'd80 + {6'd0, x[9:3]};
    assign font_addr = {char_code, y[2:0]};
    assign pixel = font_row[3'd7 - x[2:0]];
endmodule
