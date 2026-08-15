# Package the already routed VEK385 checkpoint from a short working directory.
# This avoids Windows path-length problems in the generated Versal PLM build.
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
set repo_root [file normalize [file join $script_dir ".."]]
if {[llength $argv] >= 1 && [string length [lindex $argv 0]] > 0} {
    set repo_root [file normalize [lindex $argv 0]]
}

set build_root [file join $repo_root "build"]
set routed_dcp [file join $build_root "vivado" "vek385_packet_router.runs" \
    "impl_1" "packet_router_wrapper_routed.dcp"]
set output_pdi [file join $build_root "vek385_packet_router.pdi"]

if {![file isfile $routed_dcp]} {
    package_fail "Routed checkpoint not found: $routed_dcp"
}

file mkdir [file join $build_root "pdi_work"]
cd [file join $build_root "pdi_work"]
puts "INFO: Opening routed checkpoint: $routed_dcp"
open_checkpoint $routed_dcp
puts "INFO: Writing programmable device image: $output_pdi"
write_device_image -force $output_pdi
puts "INFO: Programmable device image created: $output_pdi"
close_design
