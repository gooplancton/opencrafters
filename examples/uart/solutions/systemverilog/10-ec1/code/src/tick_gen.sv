// Pulses `tick` for one cycle every `divisor` cycles.
module tick_gen (
    input  logic        clk,
    input  logic        rst,
    input  logic [15:0] divisor,
    output logic        tick
);
    logic [15:0] counter;
    always_ff @(posedge clk) begin
        if (rst || counter == divisor - 16'd1) counter <= 16'd0;
        else                                   counter <= counter + 16'd1;
    end
    assign tick = counter == divisor - 16'd1;
endmodule
