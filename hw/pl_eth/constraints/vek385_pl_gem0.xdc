#######################################################################
# VEK385 Rev B PL GEM0 / J53B constraints
#
# Pin locations are derived from AMD RDF0707:
#   VE3858VSVA2112_XDC_VEK385_RevB1_SCH_07162025.xdc
# RDF0707 supports VEK385 revisions B1 and B2. Signal names below are
# adapted only to match the generated AXI Ethernet top-level wrapper.
#
# AMD UG1712 lists VCCO_40X as 3.30 V, therefore the RDF0707 LVCMOSxx
# placeholders for banks 400 and 402 are resolved here as LVCMOS33.
#######################################################################

# RGMII transmit: PL to DP83867 U114
set_property PACKAGE_PIN W46  [get_ports {PL_GEM0_RGMII_td[0]}]
set_property PACKAGE_PIN V46  [get_ports {PL_GEM0_RGMII_td[1]}]
set_property PACKAGE_PIN Y45  [get_ports {PL_GEM0_RGMII_td[2]}]
set_property PACKAGE_PIN Y46  [get_ports {PL_GEM0_RGMII_td[3]}]
set_property PACKAGE_PIN AA44 [get_ports {PL_GEM0_RGMII_txc}]
set_property PACKAGE_PIN AA45 [get_ports {PL_GEM0_RGMII_tx_ctl}]

# RGMII receive: DP83867 U114 to PL
set_property PACKAGE_PIN W44  [get_ports {PL_GEM0_RGMII_rd[0]}]
set_property PACKAGE_PIN W45  [get_ports {PL_GEM0_RGMII_rd[1]}]
set_property PACKAGE_PIN Y43  [get_ports {PL_GEM0_RGMII_rd[2]}]
set_property PACKAGE_PIN W43  [get_ports {PL_GEM0_RGMII_rd[3]}]
set_property PACKAGE_PIN AA42 [get_ports {PL_GEM0_RGMII_rxc}]
set_property PACKAGE_PIN AA43 [get_ports {PL_GEM0_RGMII_rx_ctl}]

# MDIO management and dedicated active-low PHY reset
set_property PACKAGE_PIN Y40 [get_ports {PL_GEM0_MDIO_mdc}]
set_property PACKAGE_PIN W41 [get_ports {PL_GEM0_MDIO_mdio_io}]
set_property PACKAGE_PIN T40 [get_ports {PL_GEM0_RST_B[0]}]

set_property IOSTANDARD LVCMOS33 [get_ports {
    PL_GEM0_RGMII_td[*]
    PL_GEM0_RGMII_txc
    PL_GEM0_RGMII_tx_ctl
    PL_GEM0_RGMII_rd[*]
    PL_GEM0_RGMII_rxc
    PL_GEM0_RGMII_rx_ctl
    PL_GEM0_MDIO_mdc
    PL_GEM0_MDIO_mdio_io
    PL_GEM0_RST_B[0]
}]
