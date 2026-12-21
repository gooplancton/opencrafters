// Stage 1: `y` is 1 when at least two of the three inputs are 1.
//
// Each later stage adds a module. Put each one in its own file in src/,
// named after the module (src/counter.sv, src/tick_gen.sv, ...).
module majority (
    input  logic a,
    input  logic b,
    input  logic c,
    output logic y
);
    // Uncomment the code below to pass the first stage
    // assign y = (a & b) | (a & c) | (b & c);
endmodule
