// Moves loaded and stored bytes between registers and the memory's byte lanes.
module load_store (
    input  logic [2:0]  funct3,
    input  logic [1:0]  offset,
    input  logic [31:0] store_value,
    input  logic [31:0] mem_rdata,
    output logic [31:0] mem_wdata,
    output logic [3:0]  mem_wmask,
    output logic [31:0] load_value
);
    logic [31:0] shifted;
    always_comb begin
        mem_wdata = store_value << {offset, 3'b000};
        shifted   = mem_rdata >> {offset, 3'b000};
        case (funct3[1:0])
            2'b00:   mem_wmask = 4'b0001 << offset;
            2'b01:   mem_wmask = 4'b0011 << offset;
            default: mem_wmask = 4'b1111;
        endcase
        case (funct3)
            3'b000:  load_value = {{24{shifted[7]}}, shifted[7:0]};
            3'b001:  load_value = {{16{shifted[15]}}, shifted[15:0]};
            3'b100:  load_value = {24'd0, shifted[7:0]};
            3'b101:  load_value = {16'd0, shifted[15:0]};
            default: load_value = shifted;
        endcase
    end
endmodule
