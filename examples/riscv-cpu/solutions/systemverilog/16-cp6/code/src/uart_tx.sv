// Sends bytes serially: a start bit (0), 8 data bits (LSB first), a stop bit (1).
module uart_tx (
    input  logic        clk,
    input  logic        rst,
    input  logic [15:0] divisor,
    input  logic [7:0]  data,
    input  logic        valid,
    output logic        tx,
    output logic        ready
);
    logic [9:0]  frame;
    logic [3:0]  bits_left;
    logic [15:0] timer;
    assign ready = bits_left == 4'd0;
    assign tx    = ready || frame[0];
    always_ff @(posedge clk) begin
        if (rst) begin
            bits_left <= 4'd0;
            timer     <= 16'd0;
        end else if (ready) begin
            if (valid) begin
                frame     <= {1'b1, data, 1'b0};
                bits_left <= 4'd10;
                timer     <= divisor - 16'd1;
            end
        end else if (timer != 16'd0) begin
            timer <= timer - 16'd1;
        end else begin
            frame     <= {1'b1, frame[9:1]};
            bits_left <= bits_left - 4'd1;
            timer     <= divisor - 16'd1;
        end
    end
endmodule
