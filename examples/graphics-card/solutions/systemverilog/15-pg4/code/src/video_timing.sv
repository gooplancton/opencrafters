// Where the beam is, for 640x480 at 60 Hz.
module video_timing (
    input  logic       clk,
    input  logic       rst,
    output logic [9:0] x,
    output logic [9:0] y,
    output logic       hsync,
    output logic       vsync,
    output logic       visible
);
    localparam logic [9:0] WIDTH = 640, H_FRONT = 16, H_SYNC = 96, H_TOTAL = 800;
    localparam logic [9:0] HEIGHT = 480, V_FRONT = 10, V_SYNC = 2, V_TOTAL = 525;

    always_ff @(posedge clk) begin
        if (rst) begin
            x <= 0;
            y <= 0;
        end else if (x == H_TOTAL - 1) begin
            x <= 0;
            y <= y == V_TOTAL - 1 ? 10'd0 : y + 1;
        end else begin
            x <= x + 1;
        end
    end

    assign visible = x < WIDTH && y < HEIGHT;
    assign hsync = !(x >= WIDTH + H_FRONT && x < WIDTH + H_FRONT + H_SYNC);
    assign vsync = !(y >= HEIGHT + V_FRONT && y < HEIGHT + V_FRONT + V_SYNC);
endmodule
