// 64 direct-mapped entries: a branch target buffer with 2-bit saturating counters.
module branch_predictor (
    input  logic        clk,
    input  logic        rst,
    /* verilator lint_off UNUSEDSIGNAL */
    input  logic [31:0] pc,         // the low two bits of a pc are always 0
    input  logic        update_valid,
    input  logic [31:0] update_pc,
    /* verilator lint_on UNUSEDSIGNAL */
    input  logic        update_taken,
    input  logic [31:0] update_target,
    output logic        predict_taken,
    output logic [31:0] predict_target
);
    logic [63:0] valid;
    logic [23:0] tags [64];
    logic [31:0] targets [64];
    logic [1:0]  counters [64];

    logic [5:0] index, update_index;
    logic       update_hit;
    logic [1:0] counter;
    assign index          = pc[7:2];
    assign predict_taken  = valid[index] && tags[index] == pc[31:8] && counters[index][1];
    assign predict_target = targets[index];

    assign update_index = update_pc[7:2];
    assign update_hit   = valid[update_index] && tags[update_index] == update_pc[31:8];
    assign counter      = counters[update_index];

    always_ff @(posedge clk) begin
        if (rst) begin
            valid <= '0;
        end else if (update_valid) begin
            if (update_taken) begin
                valid[update_index]    <= 1'b1;
                tags[update_index]     <= update_pc[31:8];
                targets[update_index]  <= update_target;
                counters[update_index] <= !update_hit ? 2'd2 : counter == 2'd3 ? 2'd3 : counter + 2'd1;
            end else if (update_hit) begin
                counters[update_index] <= counter == 2'd0 ? 2'd0 : counter - 2'd1;
            end
        end
    end
endmodule
