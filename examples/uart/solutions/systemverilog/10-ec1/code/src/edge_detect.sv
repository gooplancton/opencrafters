// `rise` is high in the cycle where `signal` goes from 0 to 1.
module edge_detect (
    input  logic clk,
    input  logic rst,
    input  logic signal,
    output logic rise
);
    logic previous;
    always_ff @(posedge clk) previous <= rst ? 1'b0 : signal;
    assign rise = signal & ~previous;
endmodule
