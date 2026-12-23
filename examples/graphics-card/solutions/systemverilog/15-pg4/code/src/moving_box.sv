// A 32x32 box that moves once per frame, and bounces off the edges.
module moving_box (
    input  logic       clk,
    input  logic       rst,
    input  logic       frame,
    input  logic [9:0] x,
    input  logic [9:0] y,
    output logic       hit
);
    logic [9:0] box_x, box_y, next_x, next_y;
    logic left, up;

    assign next_x = left ? box_x - 4 : box_x + 4;
    assign next_y = up ? box_y - 2 : box_y + 2;

    always_ff @(posedge clk) begin
        if (rst) begin
            box_x <= 0;
            box_y <= 0;
            left <= 0;
            up <= 0;
        end else if (frame) begin
            box_x <= next_x;
            box_y <= next_y;
            if (next_x == 0) left <= 0;
            if (next_x == 640 - 32) left <= 1;
            if (next_y == 0) up <= 0;
            if (next_y == 480 - 32) up <= 1;
        end
    end

    assign hit = x >= box_x && x < box_x + 32 && y >= box_y && y < box_y + 32;
endmodule
