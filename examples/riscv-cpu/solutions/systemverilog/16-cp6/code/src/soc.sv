// A tiny computer: the CPU, with a UART next to the memory.
module soc (
    input  logic        clk,
    input  logic        rst,
    input  logic [15:0] divisor,
    output logic [31:0] imem_addr,
    input  logic [31:0] imem_rdata,
    output logic [31:0] dmem_addr,
    output logic [31:0] dmem_wdata,
    output logic [3:0]  dmem_wmask,
    input  logic [31:0] dmem_rdata,
    output logic        tx
);
    logic [31:0] cpu_rdata;
    logic [3:0]  cpu_wmask;
    logic        is_uart, ready;

    cpu core (.clk, .rst, .imem_addr, .imem_rdata, .dmem_addr, .dmem_wdata, .dmem_wmask(cpu_wmask), .dmem_rdata(cpu_rdata),
              .retire_valid(), .retire_pc(), .retire_rd(), .retire_wdata(), .halted());

    // Address decoding: 0x1000_0000 is the UART, everything below is memory.
    assign is_uart    = dmem_addr[31:28] == 4'h1;
    assign dmem_wmask = is_uart ? 4'd0 : cpu_wmask;
    assign cpu_rdata  = is_uart ? {31'd0, ready} : dmem_rdata;

    uart_tx uart (.clk, .rst, .divisor, .data(dmem_wdata[7:0]), .valid(is_uart && !dmem_addr[2] && cpu_wmask[0]), .tx, .ready);
endmodule
