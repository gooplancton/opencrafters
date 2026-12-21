// UART receiver: waits for a start bit, then samples every bit in its middle.
module uart_rx (
    input  logic        clk,
    input  logic        rst,
    input  logic [15:0] divisor,
    input  logic        rx,
    output logic [7:0]  data,
    output logic        valid,
    output logic        error
);
    typedef enum logic [1:0] {IDLE, START, DATA, STOP} state_t;
    state_t      state;
    logic [15:0] timer;
    logic [2:0]  bit_index;

    always_ff @(posedge clk) begin
        valid <= 1'b0;
        error <= 1'b0;
        if (rst) begin
            state <= IDLE;
            data  <= 8'd0;
        end else case (state)
            IDLE: if (!rx) begin
                timer <= (divisor >> 1) - 16'd1;   // to the middle of the start bit
                state <= START;
            end
            START: if (timer != 0) timer <= timer - 16'd1;
                   else if (rx) state <= IDLE;       // just a glitch
                   else begin timer <= divisor - 16'd1; bit_index <= 3'd0; state <= DATA; end
            DATA: if (timer != 0) timer <= timer - 16'd1;
                  else begin
                      data  <= {rx, data[7:1]};
                      timer <= divisor - 16'd1;
                      bit_index <= bit_index + 3'd1;
                      if (bit_index == 3'd7) state <= STOP;
                  end
            STOP: if (timer != 0) timer <= timer - 16'd1;
                  else begin
                      if (rx) valid <= 1'b1; else error <= 1'b1;
                      state <= IDLE;
                  end
            default: state <= IDLE;
        endcase
    end
endmodule
