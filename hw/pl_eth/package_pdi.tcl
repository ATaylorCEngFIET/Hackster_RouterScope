# Package the routed PL-Ethernet checkpoint from a short working directory.
# Argument: repository root.

proc package_fail {message} {
    puts stderr "ERROR: $message"
    exit 1
}

set required_version "2026.1"
if {![string match "${required_version}*" [version -short]]} {
    package_fail "Vivado $required_version is required; running [version -short]"
}

set script_dir [file normalize [file dirname [info script]]]
set repo_root [file normalize [file join $script_dir ".." ".."]]
if {[llength $argv] >= 1 && [string length [lindex $argv 0]] > 0} {
    set repo_root [file normalize [lindex $argv 0]]
}
set project_subdir "vivado"
if {[llength $argv] >= 2 && [string length [lindex $argv 1]] > 0} {
    set project_subdir [lindex $argv 1]
}

set build_root [file join $repo_root "build_pl_eth"]
set routed_dcp [file join $build_root $project_subdir "vek385_pl_eth_router.runs" \
    "impl_1" "pl_eth_router_wrapper_routed.dcp"]
set output_pdi [file join $build_root "vek385_pl_eth_router.pdi"]

if {![file isfile $routed_dcp]} {
    package_fail "Routed checkpoint not found: $routed_dcp"
}

file mkdir [file join $build_root "pdi_work"]
cd [file join $build_root "pdi_work"]
open_checkpoint $routed_dcp
write_device_image -force $output_pdi
puts "INFO: PL-Ethernet programmable device images created under $build_root"
close_design
