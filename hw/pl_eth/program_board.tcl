# Program the combined PL-Ethernet application PDI through Vivado Hardware Manager.
# Arguments: PDI, hardware-server URL, device filter.

proc program_fail {message} {
    puts stderr "ERROR: $message"
    exit 1
}

if {[llength $argv] < 1} {
    program_fail "PDI path is required"
}
set pdi [file normalize [lindex $argv 0]]
set hw_url "TCP:localhost:3121"
if {[llength $argv] >= 2} {
    set hw_url [lindex $argv 1]
}
set device_filter {PART =~ "xc2ve3858*"}
if {[llength $argv] >= 3} {
    set device_filter [lindex $argv 2]
}
if {![file isfile $pdi]} {
    program_fail "PDI not found: $pdi"
}

open_hw_manager
connect_hw_server -url $hw_url
open_hw_target
set devices [get_hw_devices -quiet -filter $device_filter]
if {[llength $devices] == 0} {
    program_fail "No VEK385 device matched filter: $device_filter"
}
set device [lindex $devices 0]
current_hw_device $device
refresh_hw_device $device
set_property PROGRAM.FILE $pdi $device
program_hw_devices $device
puts "INFO: Programmed $device with $pdi"
close_hw_manager
