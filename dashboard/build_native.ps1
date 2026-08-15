[CmdletBinding()]
param(
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
$dashboardRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$source = Join-Path $dashboardRoot 'native\winsock_sender.cpp'
$outputDirectory = Join-Path $dashboardRoot 'bin'
$executable = Join-Path $outputDirectory 'winsock_sender.exe'
$objectFile = Join-Path $outputDirectory 'winsock_sender.obj'
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'

if (-not (Test-Path -LiteralPath $source -PathType Leaf)) {
    throw "Native source is missing: $source"
}

$needsBuild = $Force -or -not (Test-Path -LiteralPath $executable -PathType Leaf)
if (-not $needsBuild) {
    $needsBuild = (Get-Item -LiteralPath $source).LastWriteTimeUtc -gt
        (Get-Item -LiteralPath $executable).LastWriteTimeUtc
}
if (-not $needsBuild) {
    Write-Host "WinSock sender is current: $executable"
    return
}

if (-not (Test-Path -LiteralPath $vswhere -PathType Leaf)) {
    throw 'Visual Studio Build Tools were not found. Install Desktop development with C++.'
}

$installationPath = & $vswhere -latest -products * `
    -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 `
    -property installationPath
if (-not $installationPath) {
    throw 'MSVC x64 build tools were not found.'
}

$vcvars = Join-Path $installationPath 'VC\Auxiliary\Build\vcvars64.bat'
if (-not (Test-Path -LiteralPath $vcvars -PathType Leaf)) {
    throw "vcvars64.bat was not found under $installationPath"
}

New-Item -ItemType Directory -Path $outputDirectory -Force | Out-Null
$compileCommand = (
    '"{0}" >nul && cl.exe /nologo /std:c++20 /O2 /EHsc /W4 ' +
    '/D_WIN32_WINNT=0x0A00 /Fo:"{1}" /Fe:"{2}" "{3}" ws2_32.lib'
) -f $vcvars, $objectFile, $executable, $source

& $env:ComSpec /d /s /c $compileCommand
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $executable)) {
    throw "Native WinSock build failed with exit code $LASTEXITCODE"
}
if (Test-Path -LiteralPath $objectFile) {
    Remove-Item -LiteralPath $objectFile -Force
}
Write-Host "Built native WinSock engine: $executable"

