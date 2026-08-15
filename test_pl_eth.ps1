[CmdletBinding()]
param(
    [ValidateSet('Dashboard', 'Python', 'WinSock')]
    [string]$Engine = 'Dashboard',
    [string]$Address = '192.168.10.10',
    [ValidateSet('round-robin', '0', '1', '2', '3')]
    [string]$Route = 'round-robin',
    [ValidateRange(0, 1440)]
    [int]$PayloadBytes = 1400,
    [ValidateRange(1, 2147483647)]
    [long]$Count = 100000,
    [ValidateRange(0, 1000)]
    [double]$RateMbps = 0,
    [bool]$Acknowledge = $true
)

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path

if ($Engine -eq 'Dashboard') {
    & (Join-Path $RepoRoot 'dashboard\start_dashboard.ps1')
    exit $LASTEXITCODE
}

$arguments = @(
    '--port', '5001',
    '--route', $Route,
    '--payload-bytes', $PayloadBytes,
    '--count', $Count,
    '--rate-mbps', $RateMbps
)
if ($Acknowledge) {
    $arguments += '--echo'
}

if ($Engine -eq 'WinSock') {
    & (Join-Path $RepoRoot 'dashboard\build_native.ps1')
    $native = Join-Path $RepoRoot 'dashboard\bin\winsock_sender.exe'
    & $native '--address' $Address @arguments
    exit $LASTEXITCODE
}

$python = Get-Command python -ErrorAction SilentlyContinue
if ($null -ne $python) {
    & $python.Source (Join-Path $RepoRoot 'host\udp_sender.py') $Address @arguments
    exit $LASTEXITCODE
}
$launcher = Get-Command py -ErrorAction SilentlyContinue
if ($null -eq $launcher) {
    throw 'Python 3 was not found on PATH.'
}
& $launcher.Source -3 (Join-Path $RepoRoot 'host\udp_sender.py') $Address @arguments
exit $LASTEXITCODE
