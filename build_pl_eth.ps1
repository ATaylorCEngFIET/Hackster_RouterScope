[CmdletBinding()]
param(
    [ValidateSet('Hardware', 'Software', 'All')]
    [string]$Target = 'All',
    [ValidateSet('A', 'B')]
    [string]$BoardRevision = 'B',
    [ValidatePattern('^[A-Za-z0-9_-]+$')]
    [string]$VivadoProjectDirectory = 'vivado',
    [ValidatePattern('^[A-Za-z0-9_-]+$')]
    [string]$VitisWorkspaceDirectory = 'vitis',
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
$BuildRoot = Join-Path $RepoRoot 'build_pl_eth'
$BoardXdc = Join-Path $RepoRoot 'hw\pl_eth\constraints\vek385_pl_gem0.xdc'

if ($Bitstream -and $Target -in @('Hardware', 'All') -and
    -not (Test-Path -LiteralPath $BoardXdc)) {
    throw "VEK385 PL GEM0 constraints are required for a board PDI: $BoardXdc`nDownload AMD RDF0707, review the PL GEM0/J53B entries, and install them at that path."
}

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
        -source (Join-Path $RepoRoot 'hw\pl_eth\create_project.tcl') `
        -tclargs $RepoRoot $BoardRevision $bitArg $VivadoProjectDirectory
    if ($LASTEXITCODE -ne 0) {
        throw "Vivado PL-Ethernet build failed with exit code $LASTEXITCODE"
    }

    if ($Bitstream) {
        & $Vivado -mode batch -nojournal -nolog `
            -source (Join-Path $RepoRoot 'hw\pl_eth\package_pdi.tcl') `
            -tclargs $RepoRoot $VivadoProjectDirectory
        if ($LASTEXITCODE -ne 0) {
            throw "Vivado PL-Ethernet PDI packaging failed with exit code $LASTEXITCODE"
        }
        & $Vivado -mode batch -nojournal -nolog `
            -source (Join-Path $RepoRoot 'hw\pl_eth\export_implemented_xsa_run.tcl') `
            -tclargs $RepoRoot $VivadoProjectDirectory
        if ($LASTEXITCODE -ne 0) {
            throw "Vivado implemented XSA export failed with exit code $LASTEXITCODE"
        }
    }

    $Xsa = Join-Path $BuildRoot 'vek385_pl_eth_router.xsa'
    if (-not (Test-Path -LiteralPath $Xsa)) {
        throw "Vivado PL-Ethernet build did not produce $Xsa"
    }
}

if ($Target -in @('Software', 'All')) {
    $Xsa = Join-Path $BuildRoot 'vek385_pl_eth_router.xsa'
    if (-not (Test-Path -LiteralPath $Xsa)) {
        throw "Hardware XSA not found at $Xsa. Build the Hardware target first."
    }
    if (-not (Test-Path -LiteralPath $Vitis)) {
        throw "Vitis 2026.1 was not found at $Vitis"
    }
    $env:XILINX_VIVADO = $VivadoRoot
    $env:XILINX_VITIS = $VitisRoot
    $VitisWorkspace = Join-Path $BuildRoot $VitisWorkspaceDirectory
    & $Vitis -s (Join-Path $RepoRoot 'scripts\vitis\build_pl_eth_platform.py') `
        --workspace $VitisWorkspace `
        --xsa $Xsa `
        --common-src (Join-Path $RepoRoot 'sw\packet_router') `
        --variant-src (Join-Path $RepoRoot 'sw\packet_router_pl_eth')
    if ($LASTEXITCODE -ne 0) {
        throw "Vitis PL-Ethernet software build failed with exit code $LASTEXITCODE"
    }

    $Elf = Join-Path $VitisWorkspace 'packet_router_pl_eth\build\packet_router_pl_eth.elf'
    if (-not (Test-Path -LiteralPath $Elf)) {
        throw "Vitis PL-Ethernet build did not produce $Elf"
    }

    $BootPdi = Join-Path $BuildRoot 'vek385_pl_eth_router_boot.pdi'
    $PldPdi = Join-Path $BuildRoot 'vek385_pl_eth_router_pld.pdi'
    if ((Test-Path -LiteralPath $BootPdi) -and (Test-Path -LiteralPath $PldPdi)) {
        if (-not (Test-Path -LiteralPath $Bootgen)) {
            throw "Bootgen 2026.1 was not found at $Bootgen"
        }
        $AppPdi = Join-Path $BuildRoot 'vek385_pl_eth_router_app.pdi'
        $AppBif = Join-Path $BuildRoot 'vek385_pl_eth_router_app.bif'
        $elfForBif = $Elf -replace '\\', '/'
        $appBifText = @"
/* Generated combined VEK385 PL-Ethernet hardware and application image. */
new_bif:
{
    image { { type=bootimage, file=build_pl_eth/vek385_pl_eth_router_boot.pdi } }
    image { { type=bootimage, file=build_pl_eth/vek385_pl_eth_router_pld.pdi } }
    image
    {
        name=default_subsys, id=0x1c000000
        { core=a78-0, file=$elfForBif }
    }
}
"@
        [IO.File]::WriteAllText($AppBif, $appBifText, [Text.Encoding]::ASCII)
        Push-Location $RepoRoot
        try {
            & $Bootgen -arch versal_2ve_2vm `
                -image $AppBif `
                -o $AppPdi -w
            $bootgenExit = $LASTEXITCODE
        }
        finally {
            Pop-Location
        }
        if ($bootgenExit -ne 0 -or -not (Test-Path -LiteralPath $AppPdi)) {
            throw "PL-Ethernet application PDI packaging failed"
        }
        Write-Host "Combined application PDI: $AppPdi"
    }
    else {
        Write-Warning 'Boot/PLD PDI files are absent. Install the RDF0707 PL GEM0 constraints and rebuild with -Bitstream.'
    }
}

Write-Host "PL-Ethernet build completed: $Target"
