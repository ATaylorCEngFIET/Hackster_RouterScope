#!/usr/bin/env python3
"""RouteScope local web server and dual-engine packet traffic controller."""

from __future__ import annotations

import argparse
from collections import deque
from copy import deepcopy
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import socket
import statistics
import subprocess
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse
import webbrowser

DASHBOARD_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = DASHBOARD_ROOT.parent
HOST_ROOT = PROJECT_ROOT / "host"
sys.path.insert(0, str(HOST_ROOT))

from packet_protocol import (  # noqa: E402
    FLAG_ACK,
    FLAG_ECHO,
    HEADER_BYTES,
    MAX_PAYLOAD_BYTES,
    ROUTE_NAMES,
    UDP_PORT,
    PacketHeader,
    make_payload,
)

ROUTE_DESCRIPTIONS = {
    0: "PL BRAM",
    1: "LPDDR5X / XRAM",
    2: "Software CRC",
    3: "Drop counter",
}


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def finite_float(value: Any, fallback: float = 0.0) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return fallback
    return result if math.isfinite(result) else fallback


class DemoController:
    def __init__(self, native_exe: Path) -> None:
        self.native_exe = native_exe.resolve()
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._worker: threading.Thread | None = None
        self._process: subprocess.Popen[str] | None = None
        self._log_file = None
        self._state = self._initial_state()

    def _initial_state(self) -> dict[str, Any]:
        return {
            "status": "idle",
            "engine": "python",
            "nativeAvailable": self.native_exe.is_file(),
            "target": {"address": "192.168.10.10", "port": UDP_PORT},
            "config": {
                "route": "round-robin",
                "payloadBytes": 1024,
                "count": 10000,
                "rateMbps": 0,
                "echo": True,
            },
            "elapsedSeconds": 0.0,
            "totals": {
                "sent": 0,
                "acked": 0,
                "lost": 0,
                "bytes": 0,
                "mbps": 0.0,
                "verifiedMbps": 0.0,
                "ackRate": 0.0,
                "rttAvgUs": 0.0,
                "rttMinUs": 0.0,
                "rttMaxUs": 0.0,
                "cyclesAvg": 0.0,
            },
            "routes": [
                {
                    "id": route_id,
                    "name": ROUTE_DESCRIPTIONS[route_id],
                    "sent": 0,
                    "acked": 0,
                    "bytes": 0,
                    "mbps": 0.0,
                    "verifiedMbps": 0.0,
                    "lastActivityMs": 0,
                }
                for route_id in range(4)
            ],
            "history": [],
            "logs": [
                {
                    "timestamp": utc_timestamp(),
                    "level": "info",
                    "message": "RouteScope ready. Select an engine and start a run.",
                }
            ],
            "sessionLog": None,
            "lastResults": {"python": None, "winsock": None},
        }

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            self._state["nativeAvailable"] = self.native_exe.is_file()
            return deepcopy(self._state)

    def _append_log(
        self, level: str, message: str, route: int | None = None
    ) -> None:
        event: dict[str, Any] = {
            "timestamp": utc_timestamp(),
            "level": level,
            "message": message,
        }
        if route is not None:
            event["route"] = route
        self._state["logs"].append(event)
        self._state["logs"] = self._state["logs"][-250:]
        if self._log_file is not None:
            self._log_file.write(json.dumps(event, separators=(",", ":")) + "\n")
            self._log_file.flush()

    @staticmethod
    def _validate(payload: dict[str, Any]) -> dict[str, Any]:
        engine = str(payload.get("engine", "python")).lower()
        if engine not in {"python", "winsock"}:
            raise ValueError("engine must be python or winsock")

        address = str(payload.get("address", "192.168.10.10")).strip()
        try:
            socket.inet_aton(address)
        except OSError as exc:
            raise ValueError("address must be an IPv4 address") from exc

        port = int(payload.get("port", UDP_PORT))
        if not 1 <= port <= 65535:
            raise ValueError("port must be 1..65535")

        route_value = str(payload.get("route", "round-robin"))
        if route_value not in {"round-robin", "0", "1", "2", "3"}:
            raise ValueError("route must be round-robin or 0..3")

        payload_bytes = int(payload.get("payloadBytes", 1024))
        if not 0 <= payload_bytes <= MAX_PAYLOAD_BYTES:
            raise ValueError(f"payloadBytes must be 0..{MAX_PAYLOAD_BYTES}")

        count = int(payload.get("count", 10000))
        if not 1 <= count <= 100_000_000:
            raise ValueError("count must be 1..100000000")

        rate_mbps = finite_float(payload.get("rateMbps", 0.0))
        if not 0.0 <= rate_mbps <= 100_000.0:
            raise ValueError("rateMbps must be 0..100000")

        return {
            "engine": engine,
            "address": address,
            "port": port,
            "route": route_value,
            "payloadBytes": payload_bytes,
            "count": count,
            "rateMbps": rate_mbps,
            "echo": bool(payload.get("echo", True)),
        }

    def start(self, payload: dict[str, Any]) -> dict[str, Any]:
        config = self._validate(payload)
        with self._lock:
            if self._worker is not None and self._worker.is_alive():
                raise RuntimeError("a packet run is already active")
            if config["engine"] == "winsock" and not self.native_exe.is_file():
                raise RuntimeError(
                    "WinSock sender is not built; run dashboard/build_native.ps1"
                )

            self._stop_event = threading.Event()
            previous_results = deepcopy(self._state["lastResults"])
            self._state = self._initial_state()
            self._state["lastResults"] = previous_results
            self._state["status"] = "running"
            self._state["engine"] = config["engine"]
            self._state["target"] = {
                "address": config["address"],
                "port": config["port"],
            }
            self._state["config"] = {
                key: config[key]
                for key in ("route", "payloadBytes", "count", "rateMbps", "echo")
            }

            logs_dir = DASHBOARD_ROOT / "logs"
            logs_dir.mkdir(parents=True, exist_ok=True)
            log_name = (
                f"routescope-{datetime.now().strftime('%Y%m%d-%H%M%S')}-"
                f"{config['engine']}.jsonl"
            )
            log_path = logs_dir / log_name
            self._log_file = log_path.open("w", encoding="utf-8", newline="\n")
            self._state["sessionLog"] = str(log_path)
            self._append_log(
                "start",
                (
                    f"{config['engine'].title()} run to "
                    f"{config['address']}:{config['port']}; "
                    f"{config['count']:,} packets, {config['payloadBytes']} B payload"
                ),
            )

            target = self._run_python if config["engine"] == "python" else self._run_native
            self._worker = threading.Thread(
                target=self._worker_entry,
                args=(target, config),
                name=f"routescope-{config['engine']}",
                daemon=True,
            )
            self._worker.start()
            return self.snapshot()

    def stop(self) -> dict[str, Any]:
        with self._lock:
            if self._state["status"] == "running":
                self._state["status"] = "stopping"
                self._append_log("warn", "Stop requested by operator.")
            self._stop_event.set()
            process = self._process

        if process is not None and process.poll() is None:
            process.terminate()
        return self.snapshot()

    def close(self) -> None:
        self.stop()
        worker = self._worker
        if worker is not None and worker.is_alive():
            worker.join(timeout=2.0)
        with self._lock:
            if self._log_file is not None:
                self._log_file.close()
                self._log_file = None

    def _worker_entry(self, runner, config: dict[str, Any]) -> None:
        try:
            runner(config)
            with self._lock:
                result_mbps = (
                    self._state["totals"]["verifiedMbps"]
                    if config["echo"]
                    else self._state["totals"]["mbps"]
                )
                if self._state["status"] in {"running", "stopping"}:
                    self._state["status"] = (
                        "idle" if self._stop_event.is_set() else "complete"
                    )
                if self._stop_event.is_set():
                    self._append_log("warn", "Run stopped.")
                else:
                    self._append_log(
                        "complete",
                        (
                            f"Run complete: {self._state['totals']['sent']:,} packets at "
                            f"{result_mbps:.2f} Mbit/s {'ACK-verified' if config['echo'] else 'offered'}"
                        ),
                    )
                self._state["lastResults"][config["engine"]] = {
                    "mbps": result_mbps,
                    "offeredMbps": self._state["totals"]["mbps"],
                    "verifiedMbps": self._state["totals"]["verifiedMbps"],
                    "verified": config["echo"],
                    "packets": self._state["totals"]["sent"],
                    "ackRate": self._state["totals"]["ackRate"],
                }
        except Exception as exc:
            with self._lock:
                self._state["status"] = "error"
                self._append_log("error", f"{type(exc).__name__}: {exc}")
        finally:
            with self._lock:
                self._process = None
                if self._log_file is not None:
                    self._log_file.close()
                    self._log_file = None

    def _route_for(self, sequence: int, route_value: str) -> int:
        return sequence % 4 if route_value == "round-robin" else int(route_value)

    def _update_state(
        self,
        *,
        elapsed: float,
        sent: int,
        acked: int,
        payload_bytes: int,
        route_stats: list[dict[str, Any]],
        rtt_us: list[float] | None = None,
        cycles: list[int] | None = None,
    ) -> None:
        elapsed = max(elapsed, 1e-9)
        total_bytes = sent * payload_bytes
        mbps = total_bytes * 8.0 / elapsed / 1_000_000.0
        verified_mbps = acked * payload_bytes * 8.0 / elapsed / 1_000_000.0
        rtts = rtt_us or []
        board_cycles = cycles or []

        with self._lock:
            totals = self._state["totals"]
            totals.update(
                {
                    "sent": sent,
                    "acked": acked,
                    "lost": max(sent - acked, 0),
                    "bytes": total_bytes,
                    "mbps": mbps,
                    "verifiedMbps": verified_mbps,
                    "ackRate": (acked * 100.0 / sent) if sent else 0.0,
                    "rttAvgUs": statistics.fmean(rtts) if rtts else 0.0,
                    "rttMinUs": min(rtts) if rtts else 0.0,
                    "rttMaxUs": max(rtts) if rtts else 0.0,
                    "cyclesAvg": statistics.fmean(board_cycles) if board_cycles else 0.0,
                }
            )
            self._state["elapsedSeconds"] = elapsed
            now_ms = int(time.time() * 1000)
            for item in route_stats:
                route_id = int(item["id"])
                route = self._state["routes"][route_id]
                previous_sent = route["sent"]
                route_sent = int(item.get("sent", 0))
                route_acked = int(item.get("acked", 0))
                route_bytes = int(item.get("bytes", 0))
                route.update(
                    {
                        "sent": route_sent,
                        "acked": route_acked,
                        "bytes": route_bytes,
                        "mbps": route_bytes * 8.0 / elapsed / 1_000_000.0,
                        "verifiedMbps": route_acked
                        * payload_bytes
                        * 8.0
                        / elapsed
                        / 1_000_000.0,
                    }
                )
                if route["sent"] > previous_sent:
                    route["lastActivityMs"] = now_ms
            history = self._state["history"]
            point = {
                "t": round(elapsed, 3),
                "mbps": mbps,
                "verifiedMbps": verified_mbps,
                "ackRate": totals["ackRate"],
            }
            if not history or elapsed - history[-1]["t"] >= 0.18:
                history.append(point)
                self._state["history"] = history[-180:]
            elif history:
                history[-1] = point

    def _run_python(self, config: dict[str, Any]) -> None:
        destination = (config["address"], config["port"])
        flags = FLAG_ECHO if config["echo"] else 0
        per_packet_s = 0.0
        if config["rateMbps"] > 0:
            per_packet_s = (
                (config["payloadBytes"] + HEADER_BYTES)
                * 8.0
                / (config["rateMbps"] * 1_000_000.0)
            )

        sent = 0
        acked = 0
        route_stats = [
            {"id": route_id, "sent": 0, "acked": 0, "bytes": 0}
            for route_id in range(4)
        ]
        ack_window_size = 1 << 16
        sent_sequences = [-1] * ack_window_size
        sent_times_ns = [0] * ack_window_size
        rtt_us: deque[float] = deque(maxlen=ack_window_size)
        board_cycles: deque[int] = deque(maxlen=ack_window_size)
        started = time.perf_counter()
        pacing_deadline = started
        last_publish = started
        last_log = started

        if config["echo"]:
            with self._lock:
                self._append_log(
                    "info",
                    "ACK collection is asynchronous and does not gate packet transmission.",
                )

        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4 * 1024 * 1024)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 * 1024 * 1024)
            sock.setblocking(False)

            def drain_acks() -> int:
                nonlocal acked
                collected = 0
                while True:
                    try:
                        data, peer = sock.recvfrom(HEADER_BYTES)
                    except (BlockingIOError, ConnectionResetError, ConnectionRefusedError, socket.timeout):
                        break
                    except OSError as exc:
                        if getattr(exc, "winerror", None) in {10035, 10054}:
                            break
                        raise
                    try:
                        reply = PacketHeader.unpack(data)
                    except ValueError:
                        continue
                    if peer[0] != destination[0] or not (reply.flags & FLAG_ACK):
                        continue
                    slot = reply.sequence & (ack_window_size - 1)
                    if sent_sequences[slot] != reply.sequence:
                        continue
                    sent_sequences[slot] = -1
                    acked += 1
                    collected += 1
                    route_stats[reply.route]["acked"] += 1
                    rtt_us.append(
                        (time.perf_counter_ns() - sent_times_ns[slot]) / 1000.0
                    )
                    board_cycles.append(reply.board_proc_cycles)
                return collected

            for sequence in range(config["count"]):
                if self._stop_event.is_set():
                    break
                route_id = self._route_for(sequence, config["route"])
                payload = make_payload(sequence, config["payloadBytes"])
                header = PacketHeader(
                    sequence=sequence,
                    route=route_id,
                    flags=flags,
                    payload_bytes=len(payload),
                    host_tx_ns=time.time_ns(),
                )
                datagram = header.pack() + payload
                sent_at_ns = time.perf_counter_ns()
                while True:
                    try:
                        sock.sendto(datagram, destination)
                        break
                    except BlockingIOError:
                        if config["echo"]:
                            drain_acks()
                        time.sleep(0)

                sent += 1
                route_stats[route_id]["sent"] += 1
                route_stats[route_id]["bytes"] += len(payload)
                if config["echo"]:
                    slot = sequence & (ack_window_size - 1)
                    sent_sequences[slot] = sequence
                    sent_times_ns[slot] = sent_at_ns
                    if (sequence & 63) == 63:
                        drain_acks()

                now = time.perf_counter()
                if per_packet_s:
                    pacing_deadline += per_packet_s
                    remaining = pacing_deadline - now
                    while remaining > 0:
                        if remaining > 0.001:
                            time.sleep(remaining - 0.0005)
                        remaining = pacing_deadline - time.perf_counter()
                    now = time.perf_counter()

                if now - last_publish >= 0.2:
                    if config["echo"]:
                        drain_acks()
                    self._update_state(
                        elapsed=now - started,
                        sent=sent,
                        acked=acked,
                        payload_bytes=config["payloadBytes"],
                        route_stats=route_stats,
                        rtt_us=rtt_us,
                        cycles=board_cycles,
                    )
                    last_publish = now
                if now - last_log >= 1.0:
                    with self._lock:
                        self._append_log(
                            "route",
                            (
                                f"{sent:,} packets sent; "
                                f"{self._state['totals']['mbps']:.2f} Mbit/s"
                            ),
                            route_id,
                        )
                    last_log = now

            send_finished = time.perf_counter()
            send_elapsed = max(send_finished - started, 1e-9)
            if config["echo"] and not self._stop_event.is_set():
                expected_acks = sent
                ack_deadline = time.perf_counter() + 0.25
                while acked < expected_acks and time.perf_counter() < ack_deadline:
                    if not drain_acks():
                        time.sleep(0.001)
                drain_acks()

        self._update_state(
            elapsed=send_elapsed,
            sent=sent,
            acked=acked,
            payload_bytes=config["payloadBytes"],
            route_stats=route_stats,
            rtt_us=rtt_us,
            cycles=board_cycles,
        )

    def _native_command(self, config: dict[str, Any]) -> list[str]:
        command = [
            str(self.native_exe),
            "--address",
            config["address"],
            "--port",
            str(config["port"]),
            "--route",
            config["route"],
            "--payload-bytes",
            str(config["payloadBytes"]),
            "--count",
            str(config["count"]),
            "--rate-mbps",
            str(config["rateMbps"]),
            "--progress-ms",
            "200",
            "--timeout-ms",
            "250",
        ]
        if config["echo"]:
            command.append("--echo")
        return command

    def _run_native(self, config: dict[str, Any]) -> None:
        command = self._native_command(config)
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        with self._lock:
            self._process = process
            self._append_log("info", "Native WinSock engine started.")

        assert process.stdout is not None
        for raw_line in process.stdout:
            line = raw_line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                with self._lock:
                    self._append_log("warn", f"WinSock: {line[:180]}")
                continue

            if event.get("type") not in {"progress", "complete"}:
                continue
            route_stats = event.get("routes", [])
            self._update_state(
                elapsed=finite_float(event.get("elapsed_s"), 1e-9),
                sent=int(event.get("sent", 0)),
                acked=int(event.get("acked", 0)),
                payload_bytes=int(event.get("payload_bytes", config["payloadBytes"])),
                route_stats=route_stats,
            )
            with self._lock:
                totals = self._state["totals"]
                totals["mbps"] = finite_float(event.get("tx_mbps"), totals["mbps"])
                totals["ackRate"] = finite_float(
                    event.get("ack_rate"), totals["ackRate"]
                )
                totals["rttAvgUs"] = finite_float(event.get("rtt_avg_us"))
                totals["rttMinUs"] = finite_float(event.get("rtt_min_us"))
                totals["rttMaxUs"] = finite_float(event.get("rtt_max_us"))
                totals["cyclesAvg"] = finite_float(event.get("cycles_avg"))
                if event.get("type") == "progress":
                    self._append_log(
                        "route",
                        (
                            f"WinSock: {totals['sent']:,} packets at "
                            f"{totals['mbps']:.2f} Mbit/s"
                        ),
                        int(event.get("last_route", 0)),
                    )

            if self._stop_event.is_set() and process.poll() is None:
                process.terminate()
                break

        return_code = process.wait()
        if return_code != 0 and not self._stop_event.is_set():
            raise RuntimeError(f"WinSock sender exited with code {return_code}")


class DashboardHandler(BaseHTTPRequestHandler):
    controller: DemoController
    server_version = "RouteScope/1.0"

    def _send_bytes(
        self, body: bytes, content_type: str, status: int = HTTPStatus.OK
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, value: Any, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(value, separators=(",", ":"), allow_nan=False).encode("utf-8")
        self._send_bytes(body, "application/json; charset=utf-8", status)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length > 64 * 1024:
            raise ValueError("request body is too large")
        raw = self.rfile.read(length) if length else b"{}"
        value = json.loads(raw.decode("utf-8"))
        if not isinstance(value, dict):
            raise ValueError("request must be a JSON object")
        return value

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path in {"/", "/index.html"}:
            self._send_bytes(
                (DASHBOARD_ROOT / "index.html").read_bytes(),
                "text/html; charset=utf-8",
            )
        elif path == "/public/og.png":
            image_path = DASHBOARD_ROOT / "public" / "og.png"
            if image_path.is_file():
                self._send_bytes(image_path.read_bytes(), "image/png")
            else:
                self.send_error(HTTPStatus.NOT_FOUND)
        elif path == "/api/state":
            self._send_json(self.controller.snapshot())
        elif path == "/api/health":
            state = self.controller.snapshot()
            self._send_json(
                {
                    "ok": True,
                    "service": "RouteScope",
                    "nativeAvailable": state["nativeAvailable"],
                }
            )
        elif path == "/api/log":
            state = self.controller.snapshot()
            log_path = state.get("sessionLog")
            if log_path and Path(log_path).is_file():
                self._send_bytes(
                    Path(log_path).read_bytes(),
                    "application/x-ndjson; charset=utf-8",
                )
            else:
                self._send_bytes(b"", "application/x-ndjson; charset=utf-8")
        else:
            self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            if path == "/api/start":
                self._send_json(self.controller.start(self._read_json()))
            elif path == "/api/stop":
                self._send_json(self.controller.stop())
            else:
                self.send_error(HTTPStatus.NOT_FOUND)
        except (ValueError, json.JSONDecodeError) as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except RuntimeError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.CONFLICT)
        except Exception as exc:
            self._send_json(
                {"error": f"{type(exc).__name__}: {exc}"},
                HTTPStatus.INTERNAL_SERVER_ERROR,
            )

    def log_message(self, _format: str, *args: Any) -> None:
        return


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=4173)
    parser.add_argument(
        "--native-exe",
        type=Path,
        default=DASHBOARD_ROOT / "bin" / "winsock_sender.exe",
    )
    parser.add_argument("--open", action="store_true", help="open the local dashboard")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    controller = DemoController(args.native_exe)
    DashboardHandler.controller = controller
    server = ThreadingHTTPServer((args.host, args.port), DashboardHandler)
    url = f"http://{args.host}:{args.port}/"
    print(f"RouteScope listening at {url}", flush=True)
    if args.open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        print("\nStopping RouteScope...", flush=True)
    finally:
        server.shutdown()
        server.server_close()
        controller.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

