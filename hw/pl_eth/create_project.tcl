# Recreate the separate VEK385 PL-Ethernet packet-router hardware platform.
# Arguments: repo-root, board revision (A or B), build bitstream (0 or 1).

proc pl_eth_fail {message} {
    puts stderr "ERROR: $message"
    exit 1
}

set required_version "2026.1"
set actual_version [version -short]
if {![string match "${required_version}*" $actual_version]} {
    pl_eth_fail "Vivado $required_version is required; running $actual_version"
}

set script_dir [file normalize [file dirname [info script]]]
set repo_root [file normalize [file join $script_dir ".." ".."]]
if {[llength $argv] >= 1 && [string length [lindex $argv 0]] > 0} {
    set repo_root [file normalize [lindex $argv 0]]
}
set board_rev "B"
if {[llength $argv] >= 2} {
    set board_rev [string toupper [lindex $argv 1]]
}
set build_bitstream 0
if {[llength $argv] >= 3} {
    set build_bitstream [expr {[lindex $argv 2] ? 1 : 0}]
}
set project_subdir "vivado"
if {[llength $argv] >= 4 && [string length [lindex $argv 3]] > 0} {
    set project_subdir [lindex $argv 3]
}

set amd_root "C:/AMDDesignTools/2026.1"
set board_repo [file join $amd_root "data" "xhub" "boards" "XilinxBoardStore" "boards" "Xilinx"]
set ced_dir [file join $amd_root "data" "xhub" "ced" "XilinxCEDStore" "ced" "Xilinx" "IPI" "versal_common_platform" "2.0"]
set ced_tcl [file join $ced_dir "vek385_base.tcl"]
if {![file isfile $ced_tcl]} {
    pl_eth_fail "AMD VEK385 common-platform Tcl was not found at $ced_tcl"
}

switch -- $board_rev {
    A { set board_part "xilinx.com:vek385:part0:1.1" }
    B { set board_part "xilinx.com:vek385_1:part0:1.0" }
    default { pl_eth_fail "Board revision must be A or B" }
}

set_param board.repoPaths [list $board_repo]
if {[llength [get_board_parts -quiet $board_part]] == 0} {
    pl_eth_fail "Board part $board_part is not installed under $board_repo"
}

set build_root [file normalize [file join $repo_root "build_pl_eth"]]
set project_dir [file join $build_root $project_subdir]
set board_xdc [file join $repo_root "hw" "pl_eth" "constraints" "vek385_pl_gem0.xdc"]
file mkdir $build_root
puts "INFO: Creating separate VEK385 1G PL-Ethernet router for board revision $board_rev"
puts "INFO: Project directory: $project_dir"

create_project -force vek385_pl_eth_router $project_dir -part xc2ve3858-ssva2112-2MP-e-S
set_property board_part $board_part [current_project]
set_property target_language Verilog [current_project]
set_property simulator_language Mixed [current_project]
set_property source_mgmt_mode All [current_project]
set clock_adapter_file [file join $repo_root "hw" "pl_eth" "rtl" "eth_clock_metadata_adapter.sv"]
add_files -norecurse $clock_adapter_file
update_compile_order -fileset sources_1

create_bd_design pl_eth_router
source $ced_tcl
create_root_design $ced_dir pl_eth_router 100 false

# Retain PCIe on MDB5 but disable the unused common-platform MMI 10GbE
# function. This keeps the standalone BSP focused on the intended MAC.
set ps [get_bd_cells ps_wizard_0]
set_property -dict [list \
    {CONFIG.MMI_CONFIG(MDB5_GT)} {PCIe0_x2} \
    {CONFIG.PS11_CONFIG(MDB5_GT)} {PCIe0_x2} \
] $ps

# Remove the common-platform GPIO/UART examples. The BRAM route and clock
# control remain available to the packet-router software.
foreach intf_net_name {
    axi_gpio_0_GPIO axi_gpio_1_GPIO axi_gpio_2_GPIO axi_uart16550_0_UART
    ctrl_smc_M01_AXI ctrl_smc_M02_AXI ctrl_smc_M03_AXI ctrl_smc_M04_AXI
    ctrl_smc_M05_AXI
} {
    set net_obj [get_bd_intf_nets -quiet $intf_net_name]
    if {[llength $net_obj] > 0} {
        delete_bd_objs $net_obj
    }
}
foreach scalar_net_name {axi_gpio_1_ip2intc_irpt axi_gpio_2_ip2intc_irpt} {
    set net_obj [get_bd_nets -quiet $scalar_net_name]
    if {[llength $net_obj] > 0} {
        delete_bd_objs $net_obj
    }
}
foreach port_name {gpio_led gpio_pb gpio_dp pl_uart_bank705 gt_refclk1} {
    set port_obj [get_bd_intf_ports -quiet $port_name]
    if {[llength $port_obj] > 0} {
        delete_bd_objs $port_obj
    }
}
foreach cell_name {axi_gpio_0 axi_gpio_1 axi_gpio_2 axi_uart16550_0} {
    set cell_obj [get_bd_cells -quiet $cell_name]
    if {[llength $cell_obj] > 0} {
        delete_bd_objs $cell_obj
    }
}

# Delete the original interrupt tie-off so PL Ethernet and DMA can interrupt
# the A78 through a small AXI interrupt controller.
set old_irq_net [get_bd_nets -quiet irq_tie_low_dout]
if {[llength $old_irq_net] > 0} {
    delete_bd_objs $old_irq_net
}
set old_irq_cell [get_bd_cells -quiet irq_tie_low]
if {[llength $old_irq_cell] > 0} {
    delete_bd_objs $old_irq_cell
}

# AXI 1G/2.5G Ethernet Subsystem, deliberately locked to 1G RGMII and to the
# VEK385 PL GEM0 PHY address. No checksum offload is needed by this demo.
set eth [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_ethernet:8.0 axi_ethernet_0]
set_property -dict [list \
    CONFIG.PHY_TYPE {RGMII} \
    CONFIG.PHYADDR {2} \
    CONFIG.speed_1_2p5 {1G} \
    CONFIG.processor_mode {true} \
    CONFIG.Include_IO {true} \
    CONFIG.PHYADDR {2} \
    CONFIG.TXCSUM {None} \
    CONFIG.RXCSUM {None} \
    CONFIG.TXMEM {32k} \
    CONFIG.RXMEM {32k} \
    CONFIG.axisclkrate {100.0} \
    CONFIG.axiliteclkrate {100.0} \
] $eth

# Scatter-gather DMA is required by AMD's xaxiemacif lwIP adapter. A 32-bit,
# 100 MHz stream provides ample headroom for line-rate 1 Gb/s traffic.
set dma [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_dma:* axi_dma_0]
set_property -dict [list \
    CONFIG.c_include_sg {1} \
    CONFIG.c_include_mm2s {1} \
    CONFIG.c_include_s2mm {1} \
    CONFIG.c_include_mm2s_dre {1} \
    CONFIG.c_include_s2mm_dre {1} \
    CONFIG.c_m_axi_mm2s_data_width {64} \
    CONFIG.c_m_axi_s2mm_data_width {64} \
    CONFIG.c_m_axis_mm2s_tdata_width {32} \
    CONFIG.c_s_axis_s2mm_tdata_width {32} \
    CONFIG.c_mm2s_burst_size {64} \
    CONFIG.c_s2mm_burst_size {64} \
    CONFIG.c_sg_length_width {14} \
] $dma

# Each DMA memory master enters the existing VEK385 LPDDR5X NoC directly.
set aggr_noc [get_bd_cells aggr_noc]
set_property CONFIG.NUM_SI 3 $aggr_noc

set irq_concat [create_bd_cell -type ip -vlnv xilinx.com:ip:xlconcat:* eth_irq_concat]
set_property CONFIG.NUM_PORTS 3 $irq_concat
set axi_intc [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_intc:* eth_axi_intc]
set_property CONFIG.C_IRQ_CONNECTION 1 $axi_intc

# Four control slaves: route BRAM, clock control, Ethernet, DMA, and INTC.
set_property CONFIG.NUM_MI 5 [get_bd_cells ctrl_smc]
connect_bd_intf_net [get_bd_intf_pins ctrl_smc/M01_AXI] \
    [get_bd_intf_pins pl_mmi_clk_wiz/s_axi_lite]
connect_bd_intf_net [get_bd_intf_pins ctrl_smc/M02_AXI] \
    [get_bd_intf_pins axi_ethernet_0/s_axi]
connect_bd_intf_net [get_bd_intf_pins ctrl_smc/M03_AXI] \
    [get_bd_intf_pins axi_dma_0/S_AXI_LITE]
connect_bd_intf_net [get_bd_intf_pins ctrl_smc/M04_AXI] \
    [get_bd_intf_pins eth_axi_intc/s_axi]

# Standard processor-mode MAC/DMA data and checksum/status connections.
connect_bd_intf_net [get_bd_intf_pins axi_dma_0/M_AXIS_MM2S] \
    [get_bd_intf_pins axi_ethernet_0/s_axis_txd]
connect_bd_intf_net [get_bd_intf_pins axi_dma_0/M_AXIS_CNTRL] \
    [get_bd_intf_pins axi_ethernet_0/s_axis_txc]
connect_bd_intf_net [get_bd_intf_pins axi_ethernet_0/m_axis_rxd] \
    [get_bd_intf_pins axi_dma_0/S_AXIS_S2MM]
connect_bd_intf_net [get_bd_intf_pins axi_ethernet_0/m_axis_rxs] \
    [get_bd_intf_pins axi_dma_0/S_AXIS_STS]

connect_bd_intf_net [get_bd_intf_pins axi_dma_0/M_AXI_MM2S] \
    [get_bd_intf_pins aggr_noc/S00_AXI]
connect_bd_intf_net [get_bd_intf_pins axi_dma_0/M_AXI_S2MM] \
    [get_bd_intf_pins aggr_noc/S01_AXI]
connect_bd_intf_net [get_bd_intf_pins axi_dma_0/M_AXI_SG] \
    [get_bd_intf_pins aggr_noc/S02_AXI]

# PL Ethernet and DMA interrupt sources are individually visible through the
# AXI interrupt controller and one PS PL-to-LPD interrupt line.
connect_bd_net [get_bd_pins axi_ethernet_0/interrupt] [get_bd_pins eth_irq_concat/In0]
connect_bd_net [get_bd_pins axi_dma_0/mm2s_introut] [get_bd_pins eth_irq_concat/In1]
connect_bd_net [get_bd_pins axi_dma_0/s2mm_introut] [get_bd_pins eth_irq_concat/In2]
connect_bd_net [get_bd_pins eth_irq_concat/dout] [get_bd_pins eth_axi_intc/intr]
connect_bd_net [get_bd_pins eth_axi_intc/irq] [get_bd_pins ps_wizard_0/pl_lpd_irq0]
set irq_tie_low [create_bd_cell -type ip -vlnv xilinx.com:ip:xlconstant:* irq1_tie_low]
set_property -dict [list CONFIG.CONST_VAL {0} CONFIG.CONST_WIDTH {1}] $irq_tie_low
connect_bd_net [get_bd_pins irq1_tie_low/dout] [get_bd_pins ps_wizard_0/pl_lpd_irq1]

# Reconfigure the existing PL clock wizard for 100 MHz AXI and 125 MHz RGMII.
set clk_wiz [get_bd_cells clk_wizard_0]
set_property -dict [list \
    CONFIG.CLKOUT_REQUESTED_OUT_FREQUENCY {100,125.000,100.000,100.000,100.000,100.000,100.000} \
    CONFIG.CLKOUT_USED {true,true,false,false,false,false,false} \
] $clk_wiz

set axi_clk [get_bd_pins clk_wizard_0/clk_out1]
set rgmii_clk [get_bd_pins clk_wizard_0/clk_out2]
set gtx_clock_adapter [create_bd_cell -type module \
    -reference eth_clock_metadata_adapter eth_gtx_clock_adapter]
set axi_resetn [get_bd_pins rst_clk/peripheral_aresetn]

connect_bd_net $axi_clk \
    [get_bd_pins axi_ethernet_0/axis_clk] \
    [get_bd_pins axi_ethernet_0/s_axi_lite_clk] \
    [get_bd_pins axi_dma_0/s_axi_lite_aclk] \
    [get_bd_pins axi_dma_0/m_axi_mm2s_aclk] \
    [get_bd_pins axi_dma_0/m_axi_s2mm_aclk] \
    [get_bd_pins axi_dma_0/m_axi_sg_aclk] \
    [get_bd_pins aggr_noc/aclk0] \
    [get_bd_pins aggr_noc/aclk1] \
    [get_bd_pins aggr_noc/aclk2] \
    [get_bd_pins eth_axi_intc/s_axi_aclk]
connect_bd_net $rgmii_clk [get_bd_pins eth_gtx_clock_adapter/clk_in]
connect_bd_net [get_bd_pins eth_gtx_clock_adapter/clk_out] \
    [get_bd_pins axi_ethernet_0/gtx_clk]

connect_bd_net $axi_resetn \
    [get_bd_pins axi_ethernet_0/s_axi_lite_resetn] \
    [get_bd_pins axi_dma_0/axi_resetn] \
    [get_bd_pins eth_axi_intc/s_axi_aresetn]

# AXI Ethernet's software reset is performed through the attached streaming
# device. Route each AXI DMA channel reset output to its corresponding MAC
# stream, as required by PG138, so XAxiDma_Reset also resets the Ethernet data
# and status/control paths before XAxiEthernet_Reset polls MgtRdy.
connect_bd_net [get_bd_pins axi_dma_0/mm2s_prmry_reset_out_n] \
    [get_bd_pins axi_ethernet_0/axi_txd_arstn]
connect_bd_net [get_bd_pins axi_dma_0/mm2s_cntrl_reset_out_n] \
    [get_bd_pins axi_ethernet_0/axi_txc_arstn]
connect_bd_net [get_bd_pins axi_dma_0/s2mm_prmry_reset_out_n] \
    [get_bd_pins axi_ethernet_0/axi_rxd_arstn]
connect_bd_net [get_bd_pins axi_dma_0/s2mm_sts_reset_out_n] \
    [get_bd_pins axi_ethernet_0/axi_rxs_arstn]

# The RGMII I/O delay controls remain at their generated default tap values.
set delay_count_zero [create_bd_cell -type ip -vlnv xilinx.com:ip:xlconstant:* delay_count_zero]
set_property -dict [list CONFIG.CONST_VAL {0} CONFIG.CONST_WIDTH {5}] $delay_count_zero
set delay_load_zero [create_bd_cell -type ip -vlnv xilinx.com:ip:xlconstant:* delay_load_zero]
set_property -dict [list CONFIG.CONST_VAL {0} CONFIG.CONST_WIDTH {1}] $delay_load_zero
connect_bd_net [get_bd_pins delay_count_zero/dout] \
    [get_bd_pins axi_ethernet_0/idelay_cnt_val] [get_bd_pins axi_ethernet_0/odelay_cnt_val]
connect_bd_net [get_bd_pins delay_load_zero/dout] \
    [get_bd_pins axi_ethernet_0/idelay_load] [get_bd_pins axi_ethernet_0/odelay_load]

# Export the physical VEK385 PL GEM0 interface. The board XDC maps these ports
# to DP83867 U114 and J53B.
make_bd_intf_pins_external [get_bd_intf_pins axi_ethernet_0/rgmii]
set_property name PL_GEM0_RGMII [get_bd_intf_ports rgmii_0]
make_bd_intf_pins_external [get_bd_intf_pins axi_ethernet_0/mdio]
set_property name PL_GEM0_MDIO [get_bd_intf_ports mdio_0]
make_bd_pins_external [get_bd_pins axi_ethernet_0/phy_rst_n]
set_property name PL_GEM0_RST_B [get_bd_ports phy_rst_n_0]

assign_bd_address

# Keep software-visible control registers at stable addresses.
set ps_spaces [get_bd_addr_spaces -quiet -of_objects [get_bd_intf_pins ps_wizard_0/FPD_AXI_PL]]
if {[llength $ps_spaces] > 0} {
    set ps_space [lindex $ps_spaces 0]
    foreach {segment offset range} [list \
        [get_bd_addr_segs axi_bram_ctrl_0/S_AXI/Mem0] 0xB0000000 8K \
        [get_bd_addr_segs axi_ethernet_0/s_axi/Reg0]       0xB2000000 256K \
        [get_bd_addr_segs pl_mmi_clk_wiz/s_axi_lite/Reg] 0xB2040000 64K \
        [get_bd_addr_segs axi_dma_0/S_AXI_LITE/Reg]       0xB2050000 64K \
        [get_bd_addr_segs eth_axi_intc/S_AXI/Reg]         0xB2060000 64K \
    ] {
        if {[llength $segment] > 0} {
            assign_bd_address -offset $offset -range $range \
                -target_address_space $ps_space $segment -force
        }
    }
}

validate_bd_design
save_bd_design
regenerate_bd_layout

set bd_file [get_files -quiet */pl_eth_router.bd]
if {[llength $bd_file] == 0} {
    pl_eth_fail "Vivado did not create pl_eth_router.bd"
}
generate_target all $bd_file
set wrapper [make_wrapper -files $bd_file -top]
add_files -norecurse $wrapper

# AMD distributes the VEK385 PL GEM0 pinout as RDF0707. The project can be
# created and exported without it, but implementation is intentionally blocked
# until the real board constraints have been supplied.
if {[file isfile $board_xdc]} {
    add_files -fileset constrs_1 -norecurse $board_xdc
    set_property USED_IN {synthesis implementation} [get_files $board_xdc]
} elseif {$build_bitstream} {
    pl_eth_fail "PL GEM0 board constraints are missing: $board_xdc"
} else {
    puts "WARNING: PL GEM0 pin constraints are not installed; logical XSA creation is allowed, PDI implementation is not."
}

update_compile_order -fileset sources_1
write_bd_tcl -force [file join $build_root "pl_eth_router_bd.tcl"]

if {$build_bitstream} {
    puts "INFO: Running PL-Ethernet synthesis and implementation."
    launch_runs impl_1 -to_step route_design -jobs 8
    wait_on_run impl_1
    if {[get_property PROGRESS [get_runs impl_1]] ne "100%"} {
        pl_eth_fail "Implementation did not complete"
    }
    puts "INFO: Routed design is ready for PDI packaging."
} else {
    write_hw_platform -fixed -force [file join $build_root "vek385_pl_eth_router.xsa"]
}

report_ip_status
puts "INFO: Vivado project: [file join $project_dir vek385_pl_eth_router.xpr]"
if {!$build_bitstream} {
    puts "INFO: Logical hardware platform: [file join $build_root vek385_pl_eth_router.xsa]"
}
close_project
