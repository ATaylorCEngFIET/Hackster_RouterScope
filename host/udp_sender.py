#!/usr/bin/env python3
"""Send reproducible PKTR datagrams to the VEK385 routing demo."""

from __future__ import annotations

import argparse
import socket
import statistics
import time

from packet_protocol import (
    FLAG_ACK,
    FLAG_ECHO,
    HEADER_BYTES,
    MAX_PAYLOAD_BYTES,
    ROUTE_NAMES,
    UDP_PORT,
    PacketHeader,
    make_payload,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("address", nargs="?", default="192.168.10.10")
    parser.add_argument("--port", type=int, default=UDP_PORT)
    parser.add_argument(
        "--route",
        default="round-robin",
        choices=["0", "1", "2", "3", "round-robin"],
        help="destination: 0=PL, 1=XRAM, 2=software, 3=drop",
    )
    parser.add_argument("--payload-bytes", type=int, default=1024)
    parser.add_argument("--count", type=int, default=1000)
    parser.add_argument(
        "--rate-mbps", type=float, default=0.0,
        help="target UDP payload rate; zero sends as fast as Python allows",
    )
    parser.add_argument("--echo", action="store_true")
    parser.add_argument("--timeout", type=float, default=0.25)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not 0 <= args.payload_bytes <= MAX_PAYLOAD_BYTES:
        raise SystemExit(f"--payload-bytes must be 0..{MAX_PAYLOAD_BYTES}")
    if args.count <= 0:
        raise SystemExit("--count must be positive")

    destination = (args.address, args.port)
    flags = FLAG_ECHO if args.echo else 0
    per_packet_s = 0.0
    if args.rate_mbps > 0.0:
        per_packet_s = ((args.payload_bytes + HEADER_BYTES) * 8.0) / (
            args.rate_mbps * 1_000_000.0
        )

    acknowledged = 0
    rtt_us: list[float] = []
    board_cycles: list[int] = []
    started = time.perf_counter()
    deadline = started

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(args.timeout)
        for sequence in range(args.count):
            route = sequence % 4 if args.route == "round-robin" else int(args.route)
            payload = make_payload(sequence, args.payload_bytes)
            tx_ns = time.time_ns()
            header = PacketHeader(
                sequence=sequence,
                route=route,
                flags=flags,
                payload_bytes=len(payload),
                host_tx_ns=tx_ns,
            )
            sent_at = time.perf_counter_ns()
            sock.sendto(header.pack() + payload, destination)

            if args.echo:
                try:
                    data, peer = sock.recvfrom(HEADER_BYTES)
                    reply = PacketHeader.unpack(data)
                    if (
                        peer[0] == destination[0]
                        and reply.sequence == sequence
                        and reply.flags & FLAG_ACK
                    ):
                        acknowledged += 1
                        rtt_us.append((time.perf_counter_ns() - sent_at) / 1000.0)
                        board_cycles.append(reply.board_proc_cycles)
                except (socket.timeout, ValueError):
                    pass

            if per_packet_s:
                deadline += per_packet_s
                remaining = deadline - time.perf_counter()
                if remaining > 0:
                    time.sleep(remaining)

    elapsed = time.perf_counter() - started
    payload_mbps = args.count * args.payload_bytes * 8 / elapsed / 1_000_000
    route_label = args.route if args.route == "round-robin" else ROUTE_NAMES[int(args.route)]
    print(
        f"sent={args.count} route={route_label} elapsed={elapsed:.3f}s "
        f"payload_rate={payload_mbps:.3f} Mbit/s"
    )
    if args.echo:
        print(f"acks={acknowledged} lost={args.count - acknowledged}")
        if rtt_us:
            print(
                f"rtt_us min={min(rtt_us):.1f} "
                f"median={statistics.median(rtt_us):.1f} max={max(rtt_us):.1f}"
            )
            print(
                f"board_proc_cycles min={min(board_cycles)} "
                f"median={statistics.median(board_cycles):.0f} "
                f"max={max(board_cycles)}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
