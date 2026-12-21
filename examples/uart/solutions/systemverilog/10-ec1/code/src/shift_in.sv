// Serial to parallel: on `shift`, `bit_in` enters at the top and everything moves down.
module shift_in (
    input  logic       clk,
    input  logic       rst,
    input  logic       bit_in,
    input  logic       shift,
    output logic [7:0] data
);
    always_ff @(posedge clk) begin
        if (rst)        data <= 8'd0;
        else if (shift) data <= {bit_in, data[7:1]};
    end
endmodule
