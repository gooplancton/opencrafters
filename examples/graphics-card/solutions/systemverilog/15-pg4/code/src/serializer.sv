// Sends ten bits, one per clock cycle, lowest bit first.
module serializer (
    input  logic       clk,
    input  logic       rst,
    input  logic [9:0] word,
    output logic       serial
);
    logic [9:0] shift;
    logic [3:0] count;
    always_ff @(posedge clk) begin
        if (rst) begin
            count <= 0;
            shift <= 0;
        end else begin
            count <= count == 9 ? 4'd0 : count + 1;
            shift <= count == 0 ? word : {1'b0, shift[9:1]};
        end
    end
    assign serial = shift[0];
endmodule
