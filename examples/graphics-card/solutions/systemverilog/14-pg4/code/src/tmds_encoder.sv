// TMDS, complete: 10 bits per byte with about as many 1s as 0s, or a control code.
module tmds_encoder (
    input  logic       clk,
    input  logic       rst,
    input  logic       visible,
    input  logic [1:0] control,
    input  logic [7:0] data,
    output logic [9:0] word
);
    logic [8:0] q;
    tmds_minimize minimize (.data, .q);

    logic [3:0] ones;
    logic signed [4:0] excess;   // 1s minus 0s in q[7:0]
    logic signed [4:0] balance;  // 1s minus 0s sent so far
    logic invert;
    logic [9:0] next;
    logic signed [4:0] word_balance;

    always_comb begin
        ones = 0;
        for (int i = 0; i < 8; i++) ones += {3'd0, q[i]};
        excess = $signed({ones, 1'b0}) - 5'sd8;
        if (balance == 0 || excess == 0) invert = !q[8];
        else invert = (balance > 0) == (excess > 0);
        next = {invert, q[8], q[7:0] ^ {8{invert}}};
        word_balance = (invert ? -excess : excess) + (invert ? 5'sd1 : -5'sd1) + (q[8] ? 5'sd1 : -5'sd1);
    end

    always_ff @(posedge clk) begin
        if (rst || !visible) begin
            balance <= 0;
            case (control)
                2'b00: word <= 10'b1101010100;
                2'b01: word <= 10'b0010101011;
                2'b10: word <= 10'b0101010100;
                2'b11: word <= 10'b1010101011;
            endcase
        end else begin
            balance <= balance + word_balance;
            word <= next;
        end
    end
endmodule
