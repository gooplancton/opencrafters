// Eight vertical bars, 80 pixels each.
module color_bars (
    input  logic [9:0] x,
    output logic [7:0] r,
    output logic [7:0] g,
    output logic [7:0] b
);
    // From left to right, green is on for 4 bars, red alternates every 2 and blue every 1.
    logic [2:0] bar;
    always_comb begin
        if (x < 80) bar = 0;
        else if (x < 160) bar = 1;
        else if (x < 240) bar = 2;
        else if (x < 320) bar = 3;
        else if (x < 400) bar = 4;
        else if (x < 480) bar = 5;
        else if (x < 560) bar = 6;
        else bar = 7;
    end
    assign g = {8{!bar[2]}};
    assign r = {8{!bar[1]}};
    assign b = {8{!bar[0]}};
endmodule
