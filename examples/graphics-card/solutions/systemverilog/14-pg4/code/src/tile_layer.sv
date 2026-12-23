// A scrolling background of 64x32 tiles, 16x16 pixels each.
module tile_layer (
    input  logic [9:0]  x,
    input  logic [9:0]  y,
    input  logic [9:0]  scroll_x,
    input  logic [8:0]  scroll_y,
    output logic [10:0] map_addr,
    input  logic [7:0]  tile,
    output logic [11:0] tile_addr,
    input  logic [63:0] tile_row,
    output logic [3:0]  color
);
    logic [9:0] map_x;
    logic [8:0] map_y;
    assign map_x = x + scroll_x;
    assign map_y = y[8:0] + scroll_y;
    assign map_addr = {map_y[8:4], map_x[9:4]};
    assign tile_addr = {tile, map_y[3:0]};
    assign color = tile_row[{4'd15 - map_x[3:0], 2'b00} +: 4];
endmodule
