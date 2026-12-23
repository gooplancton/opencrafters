// Pong. Everything moves in steps of 4 pixels, once per frame.
module pong (
    input  logic        clk,
    input  logic        rst,
    input  logic        frame,
    input  logic [3:0]  buttons,  // right down, right up, left down, left up
    input  logic [9:0]  x,
    input  logic [9:0]  y,
    output logic [10:0] font_addr,
    input  logic [7:0]  font_row,
    output logic        pixel
);
    logic [9:0] left_y, right_y, ball_x, ball_y;
    logic [3:0] left_score, right_score;
    logic to_left, up;

    function automatic logic [9:0] move_paddle(input logic [9:0] at, input logic go_up, input logic go_down);
        if (go_up && !go_down && at != 0) return at - 4;
        if (go_down && !go_up && at != 480 - 64) return at + 4;
        return at;
    endfunction

    function automatic logic touches(input logic [9:0] ball, input logic [9:0] paddle);
        return ball + 8 > paddle && ball < paddle + 64;
    endfunction

    function automatic logic [3:0] count(input logic [3:0] score);
        return score == 9 ? 4'd0 : score + 1;
    endfunction

    logic [9:0] next_left, next_right, next_x, next_y;
    assign next_left = move_paddle(left_y, buttons[0], buttons[1]);
    assign next_right = move_paddle(right_y, buttons[2], buttons[3]);
    assign next_x = to_left ? ball_x - 4 : ball_x + 4;
    assign next_y = up ? ball_y - 4 : ball_y + 4;

    always_ff @(posedge clk) begin
        if (rst) begin
            left_y <= 208;
            right_y <= 208;
            ball_x <= 316;
            ball_y <= 236;
            to_left <= 0;
            up <= 0;
            left_score <= 0;
            right_score <= 0;
        end else if (frame) begin
            left_y <= next_left;
            right_y <= next_right;
            ball_x <= next_x;
            ball_y <= next_y;
            if (next_y == 0) up <= 0;
            if (next_y == 480 - 8) up <= 1;
            if (next_x == 40 && touches(next_y, next_left)) to_left <= 0;
            if (next_x == 592 && touches(next_y, next_right)) to_left <= 1;
            if (next_x == 0 || next_x == 632) begin
                ball_x <= 316;
                ball_y <= 236;
                to_left <= !to_left;
                if (to_left) right_score <= count(right_score);
                else left_score <= count(left_score);
            end
        end
    end

    // The digits are characters from the font, 4 times larger.
    logic score_row, left_digit, right_digit;
    logic [9:0] text_y;
    assign score_row = y >= 16 && y < 48;
    assign left_digit = score_row && x >= 256 && x < 288;
    assign right_digit = score_row && x >= 352 && x < 384;
    assign text_y = y - 16;
    assign font_addr = {4'h3, right_digit ? right_score : left_score, text_y[4:2]};

    logic left_paddle, right_paddle, ball, net;
    assign left_paddle = x >= 32 && x < 40 && y >= left_y && y < left_y + 64;
    assign right_paddle = x >= 600 && x < 608 && y >= right_y && y < right_y + 64;
    assign ball = x >= ball_x && x < ball_x + 8 && y >= ball_y && y < ball_y + 8;
    assign net = x >= 318 && x < 322 && !y[4];
    assign pixel = left_paddle || right_paddle || ball || net
        || ((left_digit || right_digit) && font_row[3'd7 - x[4:2]]);
endmodule
