// TMDS, first step: 8 bits become 9 with few transitions.
module tmds_minimize (
    input  logic [7:0] data,
    output logic [8:0] q
);
    logic [3:0] ones;
    logic use_xnor;
    always_comb begin
        ones = 0;
        for (int i = 0; i < 8; i++) ones += {3'd0, data[i]};
    end
    assign use_xnor = ones > 4 || (ones == 4 && !data[0]);

    // Written out, because every bit depends on the one before it.
    assign q[0] = data[0];
    assign q[1] = q[0] ^ data[1] ^ use_xnor;
    assign q[2] = q[1] ^ data[2] ^ use_xnor;
    assign q[3] = q[2] ^ data[3] ^ use_xnor;
    assign q[4] = q[3] ^ data[4] ^ use_xnor;
    assign q[5] = q[4] ^ data[5] ^ use_xnor;
    assign q[6] = q[5] ^ data[6] ^ use_xnor;
    assign q[7] = q[6] ^ data[7] ^ use_xnor;
    assign q[8] = !use_xnor;
endmodule
