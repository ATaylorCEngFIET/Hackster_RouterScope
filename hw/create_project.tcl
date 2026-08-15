# Recreate the VEK385 packet-router hardware platform with Vivado 2026.1.
# Arguments: repo-root, board revision (A or B), build bitstream (0 or 1).

proc router_fail {message} {
    puts stderr "ERROR: $message"
    exit 1
}

set required_version "2026.1"
set actual_version [version -short]
if {![string match "${required_version}*" $actual_version]} {
    router_fail "Vivado $required_version is required; running $actual_version"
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

set amd_root "C:/AMDDesignTools/2026.1"
set board_repo [file join $amd_root "data" "xhub" "boards" "XilinxBoardStore" "boards" "Xilinx"]
set ced_dir [file join $amd_root "data" "xhub" "ced" "XilinxCEDStore" "ced" "Xilinx" "IPI" "versal_common_platform" "2.0"]
set ced_tcl [file join $ced_dir "vek385_base.tcl"]
if {![file isfile $ced_tcl]} {
    router_fail "AMD VEK385 common-platform Tcl was not found at $ced_tcl"
}

switch -- $board_rev {
    A { set board_part "xilinx.com:vek385:part0:1.1" }
    B { set board_part "xilinx.com:vek385_1:part0:1.0" }
    default { router_fail "Board revision must be A or B" }
}

set_param board.repoPaths [list $board_repo]
if {[llength [get_board_parts -quiet $board_part]] == 0} {
    router_fail "Board part $board_part is not installed under $board_repo"
}

set build_root [file normalize [file join $repo_root "build"]]
set project_dir [file join $build_root "vivado"]
file mkdir $build_root
puts "INFO: Creating VEK385 packet router for board revision $board_rev"
puts "INFO: Project directory: $project_dir"

create_project -force vek385_packet_router $project_dir -part xc2ve3858-ssva2112-2MP-e-S
set_property board_part $board_part [current_project]
set_property target_language Verilog [current_project]
set_property simulator_language Mixed [current_project]

create_bd_design packet_router
source $ced_tcl
create_root_design $ced_dir packet_router 100 false

# The VEK385 board preset enables an unused MMI 10GbE function beside PCIe on
# MDB5. Disable only 10GbE: otherwise Vitis sees two emacps devices and excludes
# lwIP from the applicable library list for the standalone GEM0 application.
set ps [get_bd_cells ps_wizard_0]
set_property -dict [list \
    {CONFIG.MMI_CONFIG(MDB5_GT)} {PCIe0_x2} \
    {CONFIG.PS11_CONFIG(MDB5_GT)} {PCIe0_x2} \
] $ps

# Remove the common-platform demonstration GPIO and PL-UART endpoints.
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

# Retain only BRAM and clock-wizard control on the PS-to-PL SmartConnect.
set_property CONFIG.NUM_MI 2 [get_bd_cells ctrl_smc]
connect_bd_intf_net [get_bd_intf_pins ctrl_smc/M01_AXI] \
    [get_bd_intf_pins pl_mmi_clk_wiz/s_axi_lite]

# Tie the two unused PL interrupt inputs low explicitly.
set irq_tie_low [create_bd_cell -type ip -vlnv xilinx.com:ip:xlconstant irq_tie_low]
set_property -dict [list CONFIG.CONST_VAL {0} CONFIG.CONST_WIDTH {1}] $irq_tie_low
connect_bd_net [get_bd_pins irq_tie_low/dout] \
    [get_bd_pins ps_wizard_0/pl_lpd_irq0] \
    [get_bd_pins ps_wizard_0/pl_lpd_irq1]

assign_bd_address
set bram_seg [get_bd_addr_segs -quiet axi_bram_ctrl_0/S_AXI/Mem0]
if {[llength $bram_seg] == 0} {
    router_fail "Unable to locate the AXI BRAM address segment"
}
set ps_spaces [get_bd_addr_spaces -quiet -of_objects \
    [get_bd_intf_pins ps_wizard_0/FPD_AXI_PL]]
if {[llength $ps_spaces] > 0} {
    assign_bd_address -offset 0xB0000000 -range 8K \
        -target_address_space [lindex $ps_spaces 0] $bram_seg -force
}

validate_bd_design
save_bd_design
regenerate_bd_layout

set bd_file [get_files -quiet */packet_router.bd]
if {[llength $bd_file] == 0} {
    router_fail "Vivado did not create packet_router.bd"
}
generate_target all $bd_file
set wrapper [make_wrapper -files $bd_file -top]
add_files -norecurse $wrapper
update_compile_order -fileset sources_1
write_bd_tcl -force [file join $build_root "packet_router_bd.tcl"]

if {$build_bitstream} {
    puts "INFO: Running synthesis and implementation; this can take a long time."
    launch_runs impl_1 -to_step route_design -jobs 8
    wait_on_run impl_1
    if {[get_property PROGRESS [get_runs impl_1]] ne "100%"} {
        router_fail "Implementation did not complete"
    }
    puts "INFO: Routed design is ready for short-path PDI packaging."
} else {
    write_hw_platform -fixed -force [file join $build_root "vek385_packet_router.xsa"]
}

report_ip_status
if {$build_bitstream} {
    puts "INFO: Routed Vivado project created; PDI/XSA packaging is the next build step."
} else {
    puts "INFO: Hardware platform created: [file join $build_root vek385_packet_router.xsa]"
}
puts "INFO: Vivado project created: [file join $project_dir vek385_packet_router.xpr]"
close_project
