# VEK385 Standalone PS/PL Packet Routing Demonstration

This Vivado/Vitis 2026.1 reference design receives UDP traffic through the
VEK385 hardened PS GEM0 port at J52. A bare-metal application on Cortex-A78
core 0 uses lwIP's raw API to validate each packet and route its payload:

| Route | Destination | Demonstrated path |
|---:|---|---|
| 0 | PL BRAM | A78 -> FPD AXI -> SmartConnect -> AXI BRAM Controller |
| 1 | XRAM | A78 -> NoC -> onboard LPDDR5X ring buffer |
| 2 | Software | A78 buffer plus CRC-32 processing |
| 3 | Drop | Counted and discarded after validation |

No custom PL Ethernet, PHY, PL pins, RTOS, or other PL I/O are required. The
PL participates through an 8 KiB AXI BRAM destination.

## Separate 1 Gb/s PL-Ethernet variant

A second, isolated design now targets the VEK385 PL GEM0 RGMII port at J53B:

```powershell
.\build_pl_eth.ps1 -Target All -BoardRevision B -Bitstream `
    -VivadoProjectDirectory vivado_fixed `
    -VitisWorkspaceDirectory vitis_fixed
```

The verified build is in
`build_pl_eth/vivado_fixed/vek385_pl_eth_router.xpr`, with its separate Vitis
workspace under `build_pl_eth/vitis_fixed`. It uses AXI Ethernet,
scatter-gather AXI DMA, the LPDDR5X NoC, Cortex-A78 core 0, and AMD's installed
`lwip220` library. The combined board-programming image is
`build_pl_eth/vek385_pl_eth_router_app.pdi`.
See [docs/pl_ethernet_variant.md](docs/pl_ethernet_variant.md) for the design,
the proposed PL packet-bypass path, build status, and the RDF0707 constraint
requirement. The original PS-GEM design and all files under `build/` remain
unchanged.

## Contents

- `hw/create_project.tcl`: reproducible VEK385 Rev A/Rev B Vivado design
- `scripts/vitis/build_platform.py`: standalone A78_0/lwIP platform and app build
- `sw/packet_router`: target firmware
- `host/udp_sender.py`: paced and echo-verified traffic generator
- `dashboard`: live browser performance, route visualisation, and JSONL logs
- `docs/architecture.md`: architecture, memory map, and protocol
- `docs/hackster_article.md`: Hackster.io article draft
- `tests`: host protocol regression tests

Generated output goes under `build/` and is ignored by Git.

## Prerequisites

- Vivado 2026.1 and Vitis 2026.1 at `C:\AMDDesignTools\2026.1`
- VEK385 Rev B (default) or Rev A
- JTAG, UART, and an Ethernet connection to the board's J52 PS port
- Python 3.10 or newer on the host

The hardware script rejects another Vivado release to prevent IP drift.

## Build

```powershell
# Recreate the verified Vivado project and pre-synthesis XSA
.\build.ps1 -Target Hardware -BoardRevision B

# Add implementation, split boot/PLD PDIs, and the implemented XSA
.\build.ps1 -Target Hardware -BoardRevision B -Bitstream

# Build the standalone lwIP platform, application ELF, and combined PDI
.\build.ps1 -Target Software

# Rebuild everything from scratch
.\build.ps1 -Target All -BoardRevision B -Bitstream -Clean
```

Use `-BoardRevision A` for Rev A. `-Clean` removes only this repository's
generated `build` directory.

Verified outputs:

- `build/vivado/vek385_packet_router.xpr`
- `build/vek385_packet_router.xsa`
- `build/vek385_packet_router_boot.pdi`
- `build/vek385_packet_router_pld.pdi`
- `build/vek385_packet_router_app.pdi` (hardware, PL, and A78 application)
- `build/vitis/vek385_router_platform/export/vek385_router_platform/vek385_router_platform.xpfm`
- `build/vitis/packet_router/build/packet_router.elf`
- `build/packet_router_bd.tcl`

## Vitis 2026.1 validation status

Vivado and Vitis 2026.1 build 6511674 successfully completed implementation,
PDI generation, platform generation, the standalone lwIP library, and the A78
application link. The installed `lwip220_v1_4` metadata has a UTF-8 BOM and
lists Ethernet-MAC dependencies in a form that Vitis 2026.1 interprets as all
being required. The build script makes a build-local copy, removes the BOM, and
scopes the dependency to the single `emacps` instance used by GEM0. It does not
modify the AMD installation.

The routed design met timing, and all five host protocol tests pass. Physical
VEK385 traffic measurements remain to be collected on the target board.

## Run

For the simplest JTAG test, program
`build/vek385_packet_router_app.pdi` in Vivado Hardware Manager. This combined
image contains the boot image, PL configuration, and the A78 application ELF.
Alternatively, open `build/vitis` in Vitis 2026.1 and launch
`build/vitis/packet_router/build/packet_router.elf` on `cortexa78_0` using the
generated platform.

Then open the board UART at `115200 8N1`, configure the host adapter as
`192.168.10.1/24`, and connect it to the VEK385 J52 Ethernet port. The target
uses static address `192.168.10.10` and UDP port `5001`.

Round-robin functional test:

```powershell
python .\host\udp_sender.py 192.168.10.10 --route round-robin `
    --payload-bytes 1024 --count 1000 --echo
```

Controlled route-0 load:

```powershell
python .\host\udp_sender.py 192.168.10.10 --route 0 `
    --payload-bytes 1400 --count 100000 --rate-mbps 100
```

The UART reports per-route counts, rejections, sequence gaps, and the latest
software CRC. With `--echo`, the host also reports ACK loss, RTT, and routing
cycles.

## Browser demo

Start the live RouteScope dashboard after programming the board:

```powershell
cd .\dashboard
.\start_dashboard.ps1
```

Select either the portable Python sender or the compiled native WinSock engine.
Native mode is intended for maximum-rate throughput testing. Both modes update
the same route diagram, counters, chart, event stream, and downloadable log.

If Wireshark is installed, enable the packet inspector to sample and decode
outbound Ethernet, IPv4, UDP, RouteScope header, and payload fields directly in
the webpage. Capture is limited to 16 frames and is excluded from the transmit
timer. See dashboard/README.md for adapter selection and Npcap details.

## Host tests

```powershell
python -m unittest discover -s tests -v
```

## References

- [AMD VEK385 evaluation kit](https://www.amd.com/en/products/adaptive-socs-and-fpgas/evaluation-boards/vek385.html)
- [VEK385 User Guide (UG1712)](https://docs.amd.com/r/en-US/ug1712-vek385-eval-bd)
- [AMD Vitis VEK385 getting started](https://docs.amd.com/r/en-US/Vitis-Tutorials-Getting-Started/VEK385)
- [Vitis 2026.1 software repositories (UG1400)](https://docs.amd.com/r/en-US/ug1400-vitis-embedded/Creating-a-Software-Repository)
- [MicroZed Chronicles packet processing](https://www.adiuvoengineering.com/post/microzed-chronicles-zynq-mpsoc-packet-processing)
- [Original MZ638 sources](https://github.com/ATaylorCEngFIET/MZ638)

MIT licensed; see `LICENSE`.
