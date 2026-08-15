# VEK385 PL GEM0 constraints

The VEK385 board preset installed with Vivado 2026.1 does not contain the
package-pin mapping for the two PL Ethernet PHYs. AMD publishes that mapping
in the VEK385 master XDC download, RDF0707, under the AMD design-file licence.

Download RDF0707 from the **Xilinx Design Constraints** section of the
[VEK385 board page](https://www.amd.com/en/products/adaptive-socs-and-fpgas/evaluation-boards/vek385.html).
Do not substitute a constraint file from another Versal board.

The build expects the reviewed PL GEM0/J53B constraints at:

```text
hw/pl_eth/constraints/vek385_pl_gem0.xdc
```

The required board signals are the PL GEM0 RGMII transmit/receive bus, MDIO,
MDC, and the dedicated active-low PHY reset for DP83867 U114. The PHY is
strapped to MDIO address `0x02`; J53B is the lower/right-hand PL GEM0 port as
identified in AMD UG1712.

The logical XSA can be created without this file. `build_pl_eth.ps1
-Bitstream` intentionally stops when the file is absent, because a guessed
package pin or I/O standard could damage the board or produce an unusable PDI.
