# Standalone architecture and protocol

## Data plane

```mermaid
flowchart LR
    PC["Host traffic generator"] -->|"UDP / Ethernet"| PHY["J52 PHY"]
    PHY --> GEM["PS GEM0 + DMA"]
    GEM --> LWIP["standalone lwIP raw API\non A78_0"]
    LWIP --> CLASS["PKTR validator and classifier"]
    CLASS -->|"route 0"| AXI["FPD AXI to PL"]
    AXI --> BRAM["8 KiB PL BRAM ring"]
    CLASS -->|"route 1"| NOC["NoC"]
    NOC --> XRAM["1 MiB LPDDR5X ring"]
    CLASS -->|"route 2"| SW["buffer + CRC-32"]
    CLASS -->|"route 3"| DROP["drop sink"]
    CLASS -. "optional 32-byte ACK" .-> LWIP
```

The network boundary is entirely in the PS. There is no PL MAC, AXI Ethernet,
PL PHY, RTOS, or user PL-pin constraint.

The block design starts from AMD's Vivado 2026.1 VEK385 common embedded
platform. The Tcl removes demonstration GPIO/PL-UART endpoints, retains the
qualified PS/LPDDR5X/NoC setup, and maps an AXI BRAM Controller behind the PS
FPD AXI master. It also disables the preset's unused MMI 10GbE function while
retaining PCIe0 x2; that leaves GEM0 as the only emacps device exposed to lwIP.

## Standalone execution model

```mermaid
flowchart LR
    A["xemacif_input"] --> B["raw UDP callback"]
    B --> C["copy bounded pbuf"]
    C --> D["validate and route"]
    D --> E["optional udp_sendto ACK"]
    E --> F["periodic statistics"]
    F --> A
```

The callback handles chained pbufs with `pbuf_copy_partial`, rejects an
oversized datagram, routes a contiguous bounded buffer, optionally sends a
32-byte ACK, and always frees the received pbuf. No tasks, sockets, mutexes, or
scheduler are involved.

## Wire format

Every UDP payload starts with this packed little-endian 32-byte header:

| Offset | Size | Field | Meaning |
|---:|---:|---|---|
| 0 | 4 | `magic` | `0x504B5452` (`PKTR`) |
| 4 | 4 | `sequence` | Sender sequence modulo 2^32 |
| 8 | 1 | `route` | 0=PL, 1=XRAM, 2=software, 3=drop |
| 9 | 1 | `flags` | bit 0=request ACK, bit 7=ACK |
| 10 | 2 | `header_bytes` | Must be 32 |
| 12 | 4 | `payload_bytes` | 0 through 1440 |
| 16 | 8 | `host_tx_ns` | Host timestamp, echoed unchanged |
| 24 | 8 | `board_proc_cycles` | Filled in by a board ACK |

The UDP payload length must equal `header_bytes + payload_bytes`. The maximum
keeps IP/UDP/Ethernet within a normal 1500-byte MTU.

## Destinations

- Route 0 writes a wrapping 8 KiB PL BRAM aperture. The generated BSP address
  macro is preferred; `0xB0000000` is the common-platform fallback.
- Route 1 writes a 1 MiB aligned LPDDR5X ring in `.xram_buffer`.
- Route 2 retains up to 2048 bytes and computes reflected CRC-32 using
  polynomial `0xEDB88320` over the complete payload.
- Route 3 performs validation/accounting without destination traffic.

## Network and memory settings

| Item | Value |
|---|---|
| Board IP | `192.168.10.10/24` |
| Host/gateway | `192.168.10.1` |
| UDP port | `5001` |
| Ethernet | hardened GEM0 at J52 |
| PL BRAM | 8 KiB requested at `0xB0000000` |
| XRAM ring | 1 MiB in application LPDDR5X |

## Measurement

Measure routes separately. Record payload bytes, offered/received datagrams,
payload Mbit/s, rejections, sequence gaps, host NIC/OS, and connection topology.
Echo traffic changes the benchmark; use it for functional/latency evidence and
disable it for maximum unidirectional throughput.
