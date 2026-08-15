# RouteScope dashboard

RouteScope is the local browser control panel for the VEK385 packet-routing demonstration. It drives the same 32-byte `PKTR` protocol used by the command-line host tests and provides two interchangeable traffic engines:

- **Python** — transparent reference implementation, ideal for functional testing and code walkthroughs.
- **WinSock C++** — optimized native Windows sender for high packet rates and performance demonstrations.

## Start it

From PowerShell:

```powershell
cd C:\GIT\vek_385_eth\dashboard
.\start_dashboard.ps1
```

The launcher builds the native sender when needed, starts the local bridge, and opens `http://127.0.0.1:4173/`. Press **Ctrl+C** in the launcher terminal to stop it.

## Board setup

1. Program [the application PDI](../build_pl_eth/vek385_pl_eth_router_app.pdi).
2. Connect to the standalone application's UART at **115200 8-N-1**.
3. Give the host Ethernet adapter the static address **192.168.10.1/24**.
4. The board listens at **192.168.10.10 UDP port 5001**.
5. Browser runs request route acknowledgements in the background, while the webpage reports sender-side offered performance without displaying ACK, RTT, or cycle telemetry.
6. For detailed board-reception diagnostics, run `host\udp_sender.py` from the command line with `--echo`; this reports acknowledgement loss, RTT, and board cycle counts.

For browser performance runs, select **WinSock**, use at least 100,000 packets, and use a 1400-byte payload. The throughput timer covers the transmit burst only; acknowledgements are collected asynchronously and do not gate packet transmission.

Route 3 discards its payload after validation but still returns an acknowledgement to confirm that the route was exercised.

Round-robin traffic exercises all four destinations: PL BRAM, LPDDR5X/XRAM, software CRC, and drop counter. You can also lock traffic to one route.

## Wireshark packet inspector

When Wireshark is installed, the launcher automatically finds C:\Program Files\Wireshark\tshark.exe. Enable **Wireshark packet inspector** in the traffic controls and leave the adapter on **Auto-detect board link**. For the default setup, RouteScope maps the 192.168.10.10 target through host address 192.168.10.1 to **Ethernet 2**.

Each run captures a bounded sample of at most 16 matching outbound UDP frames. The webpage shows:

- Ethernet source/destination MAC and EtherType
- IPv4 addresses, length, TTL, and protocol
- UDP ports, length, and checksum status
- The decoded 32-byte RouteScope header: magic, sequence, route, flags, payload length, host timestamp, and board cycles
- Application payload and hexadecimal previews

The capture is started before the sender timer and stopped after the measured transmit burst, so capture startup/flush time is excluded from the reported throughput. The 16-frame limit prevents tshark from becoming a sustained 1 Gb/s performance bottleneck. If automatic adapter selection is not possible, select the Wireshark interface explicitly. Npcap must permit captures for the current Windows user.

## Results and logs

The dashboard shows offered payload throughput in Mbit/s, packet rate, elapsed time, packets sent, per-route activity, and a live timeline. Each run writes newline-delimited JSON events under `dashboard\logs`. **Export JSONL** downloads the active session log.

The first native build requires the installed Visual Studio C++ Build Tools. Rebuild explicitly with:

```powershell
.\build_native.ps1 -Force
```

