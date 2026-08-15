[CmdletBinding()]
param(
    [ValidateRange(1024, 65535)]
    [int]$Port = 4173,

    [switch]$NoOpen
)

$ErrorActionPreference = 'Stop'
$dashboardRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$buildScript = Join-Path $dashboardRoot 'build_native.ps1'
$serverScript = Join-Path $dashboardRoot 'bridge\server.py'
$nativeExecutable = Join-Path $dashboardRoot 'bin\winsock_sender.exe'

& $buildScript

$pythonCommand = Get-Command python -ErrorAction SilentlyContinue
$pythonArguments = @()
if ($null -ne $pythonCommand) {
    $pythonExecutable = $pythonCommand.Source
} else {
    $launcher = Get-Command py -ErrorAction SilentlyContinue
    if ($null -eq $launcher) {
        throw 'Python 3 was not found on PATH.'
    }
    $pythonExecutable = $launcher.Source
    $pythonArguments += '-3'
}

$pythonArguments += @(
    '-B',
    $serverScript,
    '--port',
    $Port,
    '--native-exe',
    $nativeExecutable
)
if (-not $NoOpen) {
    $pythonArguments += '--open'
}

Write-Host ''
Write-Host "RouteScope will run at http://127.0.0.1:$Port/"
Write-Host 'Press Ctrl+C to stop the local dashboard.'
Write-Host ''
& $pythonExecutable @pythonArguments
exit $LASTEXITCODE

