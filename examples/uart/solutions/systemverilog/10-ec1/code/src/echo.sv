// Receives bytes, upper-cases letters, and sends them back.
module echo (
    input  logic        clk,
    input  logic        rst,
    input  logic [15:0] divisor,
    input  logic        rx,
    output logic        tx
);
    logic [7:0] rx_data, head;
    logic rx_valid, rx_error, empty, full, ready;
    logic [4:0] count;

    uart_rx receiver (.clk, .rst, .divisor, .rx, .data(rx_data), .valid(rx_valid), .error(rx_error));

    wire [7:0] upper = (rx_data >= "a" && rx_data <= "z") ? rx_data - 8'd32 : rx_data;
    wire send = !empty && ready;

    fifo buffer (.clk, .rst, .push(rx_valid), .push_data(upper), .pop(send),
                 .pop_data(head), .empty, .full, .count);

    uart_tx transmitter (.clk, .rst, .divisor, .data(head), .valid(!empty), .tx, .ready);
endmodule
