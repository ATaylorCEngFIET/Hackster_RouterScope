[CmdletBinding()]
param(
    [ValidateSet('Hardware', 'Software', 'All')]
    [string]$Target = 'All',
    [ValidateSet('A', 'B')]
    [string]$BoardRevision = 'B',
    [switch]$Bitstream,
    [switch]$Clean
)

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$AmdRoot = 'C:\AMDDesignTools\2026.1'
$VivadoRoot = Join-Path $AmdRoot 'Vivado'
$VitisRoot = Join-Path $AmdRoot 'Vitis'
$Vivado = Join-Path $VivadoRoot 'bin\vivado.bat'
$Vitis = Join-Path $VitisRoot 'bin\vitis.bat'
$Bootgen = Join-Path $VitisRoot 'bin\bootgen.bat'
$BuildRoot = Join-Path $RepoRoot 'build'

if ($Clean -and (Test-Path -LiteralPath $BuildRoot)) {
    $resolvedRepo = (Resolve-Path -LiteralPath $RepoRoot).Path
    $resolvedBuild = (Resolve-Path -LiteralPath $BuildRoot).Path
    if (-not $resolvedBuild.StartsWith($resolvedRepo + [IO.Path]::DirectorySeparatorChar)) {
        throw "Refusing to clean a build directory outside the repository: $resolvedBuild"
    }
    Remove-Item -LiteralPath $resolvedBuild -Recurse -Force
}
New-Item -ItemType Directory -Path $BuildRoot -Force | Out-Null

if ($Target -in @('Hardware', 'All')) {
    if (-not (Test-Path -LiteralPath $Vivado)) {
        throw "Vivado 2026.1 was not found at $Vivado"
    }
    $env:XILINX_VIVADO = $VivadoRoot
    $env:XILINX_VITIS = $VivadoRoot
    $bitArg = if ($Bitstream) { '1' } else { '0' }
    & $Vivado -mode batch -nojournal -nolog `
        -source (Join-Path $RepoRoot 'hw\create_project.tcl') `
        -tclargs $RepoRoot $BoardRevision $bitArg
    if ($LASTEXITCODE -ne 0) {
        throw "Vivado hardware build failed with exit code $LASTEXITCODE"
    }
    if ($Bitstream) {
        & $Vivado -mode batch -nojournal -nolog `
            -source (Join-Path $RepoRoot 'hw\package_pdi.tcl') `
            -tclargs $RepoRoot
        if ($LASTEXITCODE -ne 0) {
            throw "Vivado PDI packaging failed with exit code $LASTEXITCODE"
        }
        & $Vivado -mode batch -nojournal -nolog `
            -source (Join-Path $RepoRoot 'hw\export_implemented_xsa_run.tcl') `
            -tclargs $RepoRoot
        if ($LASTEXITCODE -ne 0) {
            throw "Vivado implemented XSA export failed with exit code $LASTEXITCODE"
        }
        $HardwareArtifacts = @(
            (Join-Path $BuildRoot 'vek385_packet_router_boot.pdi')
            (Join-Path $BuildRoot 'vek385_packet_router_pld.pdi')
            (Join-Path $BuildRoot 'vek385_packet_router.xsa')
        )
        foreach ($Artifact in $HardwareArtifacts) {
            if (-not (Test-Path -LiteralPath $Artifact)) {
                throw "Vivado hardware build did not produce $Artifact"
            }
        }
    }
}

if ($Target -in @('Software', 'All')) {
    $Xsa = Join-Path $BuildRoot 'vek385_packet_router.xsa'
    if (-not (Test-Path -LiteralPath $Xsa)) {
        throw "Hardware XSA not found at $Xsa. Build the Hardware target first."
    }
    if (-not (Test-Path -LiteralPath $Vitis)) {
        throw "Vitis 2026.1 was not found at $Vitis"
    }
    $env:XILINX_VIVADO = $VivadoRoot
    $env:XILINX_VITIS = $VitisRoot
    & $Vitis -s (Join-Path $RepoRoot 'scripts\vitis\build_platform.py') `
        --workspace (Join-Path $BuildRoot 'vitis') `
        --xsa $Xsa `
        --app-src (Join-Path $RepoRoot 'sw\packet_router')
    if ($LASTEXITCODE -ne 0) {
        throw "Vitis software build failed with exit code $LASTEXITCODE"
    }
    $Elf = Join-Path $BuildRoot 'vitis\packet_router\build\packet_router.elf'
    if (-not (Test-Path -LiteralPath $Elf)) {
        throw "Vitis software build did not produce $Elf"
    }
    $BootPdi = Join-Path $BuildRoot 'vek385_packet_router_boot.pdi'
    $PldPdi = Join-Path $BuildRoot 'vek385_packet_router_pld.pdi'
    if ((Test-Path -LiteralPath $BootPdi) -and
        (Test-Path -LiteralPath $PldPdi)) {
        if (-not (Test-Path -LiteralPath $Bootgen)) {
            throw "Bootgen 2026.1 was not found at $Bootgen"
        }
        $AppPdi = Join-Path $BuildRoot 'vek385_packet_router_app.pdi'
        Push-Location $RepoRoot
        try {
            & $Bootgen -arch versal_2ve_2vm -image hw\vek385_packet_router_app.bif -o $AppPdi -w
            $bootgenExit = $LASTEXITCODE
        }
        finally {
            Pop-Location
        }
        if ($bootgenExit -ne 0) {
            throw "Application PDI packaging failed with exit code $bootgenExit"
        }
        if (-not (Test-Path -LiteralPath $AppPdi)) {
            throw "Application PDI packaging did not produce $AppPdi"
        }
        Write-Host "Combined application PDI: $AppPdi"
    }
    else {
        Write-Warning 'Boot/PLD PDI files are absent; use -Bitstream to create the combined application PDI.'
    }
}

Write-Host "Build completed: $Target"
