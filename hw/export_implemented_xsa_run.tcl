# Export the implemented VEK385 XSA using the project implementation run.
# Argument: repository root.

proc export_fail {message} {
    puts stderr "ERROR: $message"
    exit 1
}

set script_dir [file normalize [file dirname [info script]]]
set repo_root [file normalize [file join $script_dir ".."]]
if {[llength $argv] >= 1 && [string length [lindex $argv 0]] > 0} {
    set repo_root [file normalize [lindex $argv 0]]
}

set build_root [file join $repo_root "build"]
set project_file [file join $build_root "vivado" "vek385_packet_router.xpr"]
set output_xsa [file join $build_root "vek385_packet_router.xsa"]
set run_pdi [file join $build_root "vivado" "vek385_packet_router.runs" \
    "impl_1" "packet_router_wrapper.pdi"]
set generated_boot_pdi [file join $build_root "vek385_packet_router_boot.pdi"]

if {![file isfile $project_file] || ![file isfile $generated_boot_pdi]} {
    export_fail "Implemented project or generated boot PDI is missing"
}

# Supply the successfully generated image at the run's conventional filename.
file copy -force $generated_boot_pdi $run_pdi
open_project $project_file
open_run impl_1
write_hw_platform -fixed -include_bit -force $output_xsa
puts "INFO: Implemented hardware platform created: $output_xsa"
