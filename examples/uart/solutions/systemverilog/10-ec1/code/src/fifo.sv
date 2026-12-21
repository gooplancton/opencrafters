// A 16-entry first-word-fall-through FIFO.
module fifo (
    input  logic       clk,
    input  logic       rst,
    input  logic       push,
    input  logic [7:0] push_data,
    input  logic       pop,
    output logic [7:0] pop_data,
    output logic       empty,
    output logic       full,
    output logic [4:0] count
);
    logic [7:0] memory [16];
    logic [3:0] read_ptr, write_ptr;

    assign empty    = count == 5'd0;
    assign full     = count == 5'd16;
    assign pop_data = memory[read_ptr];

    wire do_pop  = pop && !empty;
    wire do_push = push && !full;

    always_ff @(posedge clk) begin
        if (rst) begin
            read_ptr <= 4'd0; write_ptr <= 4'd0; count <= 5'd0;
        end else begin
            if (do_push) begin
                memory[write_ptr] <= push_data;
                write_ptr <= write_ptr + 4'd1;
            end
            if (do_pop) read_ptr <= read_ptr + 4'd1;
            count <= count + {4'd0, do_push} - {4'd0, do_pop};
        end
    end
endmodule
