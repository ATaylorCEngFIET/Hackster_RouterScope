// The VEK385 PS preset advertises PL0 at 99.999001 MHz. The Clocking Wizard
// therefore reports its nominal 125 MHz RGMII clock as 124.998749 MHz. That
// 10 ppm difference is well inside the Ethernet clock tolerance, but AXI
// Ethernet requires an exact 125 MHz interface annotation in IP Integrator.
// This zero-logic boundary preserves the generated clock and publishes its
// intended nominal frequency to the MAC.
module eth_clock_metadata_adapter (
    (* X_INTERFACE_INFO = "xilinx.com:signal:clock:1.0 clk_in CLK" *)
    input  wire clk_in,

    (* X_INTERFACE_INFO = "xilinx.com:signal:clock:1.0 clk_out CLK" *)
    (* X_INTERFACE_PARAMETER = "XIL_INTERFACENAME clk_out, FREQ_HZ 125000000, FREQ_TOLERANCE_HZ 12500, PHASE 0.0, INSERT_VIP 0" *)
    output wire clk_out
);

    assign clk_out = clk_in;

endmodule
