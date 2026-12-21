// Outputs 1 when at least two of the three inputs are 1.
module majority (
    input  logic a,
    input  logic b,
    input  logic c,
    output logic y
);
    assign y = (a & b) | (a & c) | (b & c);
endmodule
