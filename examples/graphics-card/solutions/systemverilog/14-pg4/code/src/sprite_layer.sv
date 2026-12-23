// Four 16x16 sprites. Their rows are loaded before each line starts.
module sprite_layer (
    input  logic         clk,
    input  logic [9:0]   x,
    input  logic [9:0]   y,
    input  logic [127:0] sprites,
    output logic [9:0]   sprite_addr,
    input  logic [63:0]  sprite_row,
    output logic         opaque,
    output logic [3:0]   color
);
    logic [63:0] rows [4];

    // At x = 640 to 643, load one row per sprite for the next line.
    logic [31:0] loading;
    logic [9:0] next_line, line;
    assign loading = sprites[{x[1:0], 5'd0} +: 32];
    assign next_line = y == 524 ? 10'd0 : y + 1;
    assign line = next_line - loading[19:10];
    assign sprite_addr = {loading[25:20], line[3:0]};
    always_ff @(posedge clk) begin
        if (x[9:2] == 160) rows[x[1:0]] <= loading[27] && line < 16 ? sprite_row : 64'd0;
    end

    // The first sprite that isn't transparent here wins.
    logic [31:0] s;
    logic [9:0] dx;
    logic [3:0] column, c;
    always_comb begin
        color = 0;
        s = 0;
        dx = 0;
        column = 0;
        c = 0;
        for (int i = 3; i >= 0; i--) begin
            s = sprites[i * 32 +: 32];
            dx = x - s[9:0];
            column = s[26] ? dx[3:0] : 4'd15 - dx[3:0];
            c = rows[i][{column, 2'b00} +: 4];
            if (dx < 16 && c != 0) color = c;
        end
    end
    assign opaque = color != 0;
endmodule
