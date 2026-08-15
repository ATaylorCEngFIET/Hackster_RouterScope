# VEK385 1 Gb/s PL-Ethernet variant

This is a separate Vivado and Vitis variant of the working PS-GEM packet
router. It leaves the original `build`, Vivado project, Vitis workspace, and
software unchanged.

## Implemented baseline

The baseline uses PL GEM0 on J53B through the TI DP83867 U114 PHY at MDIO
address `0x02`. AXI Ethernet runs in 1 Gb/s RGMII processor mode. AXI DMA uses
scatter-gather descriptors and reads/writes LPDDR5X through three direct NoC
initiator ports. The Cortex-A78 runs the standalone application using AMD's
installed `lwip220` and AXI Ethernet adapter.

```text
J53B / DP83867 U114
        |
      RGMII
        |
  AXI Ethernet 8.0 <----> AXI DMA SG <----> LPDDR5X NoC
        |                       |
        +---------- AXI control/interrupts ----------> A78 + AMD lwIP
```

The verified Vivado project is
`build_pl_eth/vivado_fixed/vek385_pl_eth_router.xpr`. The verified Vitis
workspace is `build_pl_eth/vitis_fixed` and its application is
`packet_router_pl_eth`.

## PL fast-path boundary

Frames for a purely programmable-logic application do not inherently need to
enter lwIP. The intended extension inserts a classifier on AXI Ethernet's
receive data/status streams before the DMA:

```text
                       +--> PL payload engine / BRAM / AXI master
AXI Ethernet --> parser|
                       +--> AXI DMA --> A78 --> lwIP
```

The classifier should match a dedicated EtherType or destination UDP port,
then validate the packet-router magic/header and route field. ARP, ICMP,
control traffic, malformed frames, and all unmatched packets continue to
lwIP. This preserves a conventional network interface and makes the rule
table software controlled.

The current baseline deliberately keeps the AXI Ethernet receive data and
status streams connected directly to AXI DMA. This makes the AMD AXI-Ethernet
lwIP topology discoverable and gives a known-good board bring-up point.

A true bypass must also implement the required response path. For this demo,
route packets request per-packet UDP acknowledgements containing the sequence
and processing-cycle count. Diverting a frame without either a hardware
UDP/IP/Ethernet acknowledgement generator or a small metadata notification to
the A78 would make the host report it as lost. The recommended hardware phase
therefore includes:

1. a frame parser and rule table;
2. a PL payload output with backpressure and counters;
3. an acknowledgement builder with IPv4/UDP checksums and MAC/IP/port swap;
4. arbitration into AXI Ethernet's transmit stream;
5. a control/status AXI-Lite block visible to the A78 and dashboard.

At 1 Gb/s, 32-bit AXI Stream at 100 MHz supplies 3.2 Gb/s of internal capacity,
so this architecture has comfortable headroom even with parsing and reply
generation.

## Build

Rebuild the implemented Vivado design, standalone Vitis project, and combined
application PDI using the verified side-by-side directory names:

```powershell
.\build_pl_eth.ps1 -Target All -BoardRevision B -Bitstream `
    -VivadoProjectDirectory vivado_fixed `
    -VitisWorkspaceDirectory vitis_fixed
```

The reviewed PL GEM0/J53B constraints are present under
`hw/pl_eth/constraints`. The current routed design meets timing and produces
`build_pl_eth/vek385_pl_eth_router_app.pdi` for board programming. Do not add
`-Clean` unless you intentionally want to remove all generated PL-Ethernet
artifacts before rebuilding them.
