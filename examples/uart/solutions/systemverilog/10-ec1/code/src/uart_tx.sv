// UART transmitter: 1 start bit, 8 data bits (LSB first), 1 stop bit.
module uart_tx (
    input  logic        clk,
    input  logic        rst,
    input  logic [15:0] divisor,
    input  logic [7:0]  data,
    input  logic        valid,
    output logic        tx,
    output logic        ready
);
    typedef enum logic [1:0] {IDLE, SENDING} state_t;
    state_t      state;
    logic [9:0]  frame;      // bits still to send, LSB first
    logic [3:0]  bits_left;
    logic [15:0] timer;

    assign ready = state == IDLE;
    assign tx    = state == IDLE ? 1'b1 : frame[0];

    always_ff @(posedge clk) begin
        if (rst) begin
            state <= IDLE;
        end else case (state)
            IDLE: if (valid) begin
                frame     <= {1'b1, data, 1'b0};
                bits_left <= 4'd10;
                timer     <= divisor - 16'd1;
                state     <= SENDING;
            end
            SENDING: begin
                if (timer != 0) begin
                    timer <= timer - 16'd1;
                end else begin
                    timer     <= divisor - 16'd1;
                    frame     <= {1'b1, frame[9:1]};
                    bits_left <= bits_left - 4'd1;
                    if (bits_left == 4'd1) state <= IDLE;
                end
            end
            default: state <= IDLE;
        endcase
    end
endmodule
