# Export an implemented PL-Ethernet XSA using the implementation run.
# Argument: repository root.

proc export_fail {message} {
    puts stderr "ERROR: $message"
    exit 1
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
set project_file [file join $build_root $project_subdir "vek385_pl_eth_router.xpr"]
set output_xsa [file join $build_root "vek385_pl_eth_router.xsa"]
set run_pdi [file join $build_root $project_subdir "vek385_pl_eth_router.runs" \
    "impl_1" "pl_eth_router_wrapper.pdi"]
set generated_boot_pdi [file join $build_root "vek385_pl_eth_router_boot.pdi"]

if {![file isfile $project_file] || ![file isfile $generated_boot_pdi]} {
    export_fail "Implemented project or generated boot PDI is missing"
}

file copy -force $generated_boot_pdi $run_pdi
open_project $project_file
open_run impl_1
write_hw_platform -fixed -include_bit -force $output_xsa
puts "INFO: Implemented PL-Ethernet hardware platform created: $output_xsa"
