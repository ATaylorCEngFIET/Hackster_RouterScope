[CmdletBinding()]
param(
    [string]$Pdi = '',
    [string]$HardwareServer = 'TCP:localhost:3121',
    [string]$DeviceFilter = 'PART =~ "xc2ve3858*"'
)

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$Vivado = 'C:\AMDDesignTools\2026.1\Vivado\bin\vivado.bat'
if ([string]::IsNullOrWhiteSpace($Pdi)) {
    $Pdi = Join-Path $RepoRoot 'build_pl_eth\vek385_pl_eth_router_app.pdi'
}
$Pdi = [IO.Path]::GetFullPath($Pdi)

if (-not (Test-Path -LiteralPath $Vivado)) {
    throw "Vivado 2026.1 was not found at $Vivado"
}
if (-not (Test-Path -LiteralPath $Pdi)) {
    throw "Programming image not found: $Pdi`nInstall the RDF0707 constraints, then run .\build_pl_eth.ps1 -Target All -Bitstream."
}

& $Vivado -mode batch -nojournal -nolog `
    -source (Join-Path $RepoRoot 'hw\pl_eth\program_board.tcl') `
    -tclargs $Pdi $HardwareServer $DeviceFilter
if ($LASTEXITCODE -ne 0) {
    throw "Board programming failed with exit code $LASTEXITCODE"
}
