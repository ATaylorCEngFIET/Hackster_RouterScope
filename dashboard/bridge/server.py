#!/usr/bin/env python3
"""RouteScope local web server and dual-engine packet traffic controller."""

from __future__ import annotations

import argparse
from collections import deque
from copy import deepcopy
import csv
from datetime import datetime, timezone
import ipaddress
import json
import math
from pathlib import Path
import re
import shutil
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

TSHARK_FIELDS = (
    "frame.number",
    "frame.time_epoch",
    "frame.len",
    "eth.src",
    "eth.dst",
    "eth.type",
    "ip.src",
    "ip.dst",
    "ip.len",
    "ip.ttl",
    "udp.srcport",
    "udp.dstport",
    "udp.length",
    "udp.checksum.status",
    "udp.payload",
)


def find_tshark(explicit: Path | None = None) -> Path | None:
    """Return the installed Wireshark CLI without requiring it on PATH."""
    candidates: list[Path] = []
    if explicit is not None:
        candidates.append(explicit.expanduser())
    discovered = shutil.which("tshark")
    if discovered:
        candidates.append(Path(discovered))
    candidates.extend(
        (
            Path(r"C:\Program Files\Wireshark\tshark.exe"),
            Path(r"C:\Program Files (x86)\Wireshark\tshark.exe"),
        )
    )
    return next((path.resolve() for path in candidates if path.is_file()), None)


def hex_preview(value: bytes, limit: int = 96) -> str:
    return " ".join(f"{byte:02x}" for byte in value[:limit])


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def finite_float(value: Any, fallback: float = 0.0) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return fallback
    return result if math.isfinite(result) else fallback


class DemoController:
    def __init__(
        self, native_exe: Path, tshark_exe: Path | None = None
    ) -> None:
        self.native_exe = native_exe.resolve()
        self.tshark_exe = find_tshark(tshark_exe)
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._worker: threading.Thread | None = None
        self._process: subprocess.Popen[str] | None = None
        self._capture_process: subprocess.Popen[str] | None = None
        self._capture_thread: threading.Thread | None = None
        self._capture_stderr_thread: threading.Thread | None = None
        self._capture_stop_event = threading.Event()
        self._capture_ready_event = threading.Event()
        self._log_file = None
        self._capture_interfaces = self._discover_capture_interfaces()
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
                "captureEnabled": bool(self.tshark_exe),
                "captureInterface": "auto",
            },
            "capture": {
                "available": bool(self.tshark_exe and self._capture_interfaces),
                "enabled": bool(self.tshark_exe),
                "status": "idle" if self.tshark_exe else "unavailable",
                "interface": None,
                "interfaces": deepcopy(self._capture_interfaces),
                "captured": 0,
                "packets": [],
                "error": None,
                "sampleLimit": 16,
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
            capture = self._state["capture"]
            capture["available"] = bool(
                self.tshark_exe
                and self.tshark_exe.is_file()
                and self._capture_interfaces
            )
            capture["interfaces"] = deepcopy(self._capture_interfaces)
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

    def _discover_capture_interfaces(self) -> list[dict[str, str]]:
        if self.tshark_exe is None:
            return []
        try:
            result = subprocess.run(
                [str(self.tshark_exe), "-D"],
                check=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=6.0,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.SubprocessError):
            return []

        interfaces: list[dict[str, str]] = []
        for line in result.stdout.splitlines():
            match = re.match(r"^\s*(\d+)\.\s+(.+?)\s*$", line)
            if not match:
                continue
            interface_id, remainder = match.groups()
            name = remainder
            description = ""
            if remainder.endswith(")") and " (" in remainder:
                name, description = remainder.rsplit(" (", 1)
                description = description[:-1]
            interfaces.append(
                {
                    "id": interface_id,
                    "name": name.strip(),
                    "label": (description or name).strip(),
                }
            )
        return interfaces

    @staticmethod
    def _local_address_for(address: str, port: int) -> str | None:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
                probe.connect((address, port))
                return str(probe.getsockname()[0])
        except OSError:
            return None

    @staticmethod
    def _windows_interface_alias(address: str) -> str | None:
        powershell = shutil.which("powershell.exe") or shutil.which("powershell")
        if not powershell:
            return None
        command = (
            "Get-NetIPAddress -AddressFamily IPv4 -IPAddress '"
            + address
            + "' -ErrorAction SilentlyContinue | "
            "Select-Object -First 1 -ExpandProperty InterfaceAlias"
        )
        try:
            result = subprocess.run(
                [powershell, "-NoProfile", "-NonInteractive", "-Command", command],
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=4.0,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.SubprocessError):
            return None
        return result.stdout.strip() or None

    @staticmethod
    def _windows_interface_alias_for_target(address: str) -> str | None:
        powershell = shutil.which("powershell.exe") or shutil.which("powershell")
        if not powershell:
            return None
        command = (
            "Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | "
            "ForEach-Object { '{0}|{1}|{2}' -f "
            "$_.InterfaceAlias, $_.IPAddress, $_.PrefixLength }"
        )
        try:
            result = subprocess.run(
                [powershell, "-NoProfile", "-NonInteractive", "-Command", command],
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=4.0,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            target = ipaddress.ip_address(address)
        except (OSError, subprocess.SubprocessError, ValueError):
            return None

        matches: list[tuple[int, str]] = []
        for line in result.stdout.splitlines():
            try:
                alias, local_address, prefix_text = line.strip().split("|", 2)
                prefix = int(prefix_text)
                network = ipaddress.ip_network(
                    f"{local_address}/{prefix}", strict=False
                )
            except (ValueError, TypeError):
                continue
            if target in network and not target.is_loopback:
                matches.append((prefix, alias))
        return max(matches, default=(0, None), key=lambda item: item[0])[1]
    def _resolve_capture_interface(
        self, selected: str, address: str, port: int
    ) -> dict[str, str] | None:
        if selected != "auto":
            return next(
                (
                    item
                    for item in self._capture_interfaces
                    if item["id"] == selected
                ),
                None,
            )

        alias = self._windows_interface_alias_for_target(address)
        if not alias:
            local_address = self._local_address_for(address, port)
            if not local_address:
                return None
            alias = self._windows_interface_alias(local_address)
        if not alias:
            return None
        alias_folded = alias.casefold()
        return next(
            (
                item
                for item in self._capture_interfaces
                if item["label"].casefold() == alias_folded
                or item["name"].casefold() == alias_folded
                or alias_folded in item["label"].casefold()
            ),
            None,
        )

    def _capture_command(
        self, interface: dict[str, str], config: dict[str, Any]
    ) -> list[str]:
        assert self.tshark_exe is not None
        command = [
            str(self.tshark_exe),
            "-n",
            "-l",
            "-i",
            interface["id"],
            "-B",
            "4",
            "-s",
            "1600",
            "-f",
            f"udp dst port {config['port']} and dst host {config['address']}",
            "-Y",
            f"udp.dstport == {config['port']} && ip.dst == {config['address']}",
            "-c",
            "16",
            "-T",
            "fields",
            "-E",
            "separator=/t",
            "-E",
            "quote=d",
            "-E",
            "occurrence=f",
        ]
        for field in TSHARK_FIELDS:
            command.extend(("-e", field))
        return command

    def _start_capture(self, config: dict[str, Any]) -> None:
        capture = self._state["capture"]
        capture.update(
            {
                "enabled": True,
                "status": "starting",
                "interface": None,
                "captured": 0,
                "packets": [],
                "error": None,
            }
        )
        if self.tshark_exe is None or not self._capture_interfaces:
            capture["status"] = "unavailable"
            capture["error"] = "Wireshark/tshark or its capture interfaces were not found."
            self._append_log("warn", capture["error"])
            return

        interface = self._resolve_capture_interface(
            config["captureInterface"], config["address"], config["port"]
        )
        if interface is None:
            capture["status"] = "error"
            capture["error"] = (
                "Could not map the target route to a Wireshark interface; "
                "select the adapter explicitly."
            )
            self._append_log("warn", capture["error"])
            return

        self._capture_stop_event = threading.Event()
        self._capture_ready_event = threading.Event()
        command = self._capture_command(interface, config)
        try:
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError as exc:
            capture["status"] = "error"
            capture["error"] = f"Could not start tshark: {exc}"
            self._append_log("warn", capture["error"])
            return

        self._capture_process = process
        capture["interface"] = deepcopy(interface)
        capture["status"] = "capturing"
        self._capture_thread = threading.Thread(
            target=self._capture_stdout,
            args=(process, config["address"]),
            name="routescope-tshark-output",
            daemon=True,
        )
        self._capture_stderr_thread = threading.Thread(
            target=self._capture_stderr,
            args=(process,),
            name="routescope-tshark-status",
            daemon=True,
        )
        self._capture_thread.start()
        self._capture_stderr_thread.start()
        self._capture_ready_event.wait(timeout=1.2)
        if process.poll() is not None and capture["captured"] == 0:
            capture["status"] = "error"
            capture["error"] = capture["error"] or (
                "tshark exited before capture began. Check Npcap permissions."
            )
            self._append_log("warn", capture["error"])
            return
        # "Capturing on" can precede completion of Npcap filter activation.
        # This delay is outside the sender timer and protects very short bursts.
        time.sleep(0.18)
        self._append_log(
            "info",
            (
                f"Wireshark inspector sampling up to 16 packets on "
                f"{interface['label']}."
            ),
        )

    def _capture_stderr(self, process: subprocess.Popen[str]) -> None:
        if process.stderr is None:
            return
        for raw_line in process.stderr:
            message = raw_line.strip()
            if not message:
                continue
            if message.lower().startswith("capturing on"):
                self._capture_ready_event.set()
                continue
            lowered = message.casefold()
            if any(
                token in lowered
                for token in (
                    "permission",
                    "couldn't",
                    "cannot",
                    "no interface",
                    "error",
                    "failed",
                )
            ):
                self._capture_ready_event.set()
                with self._lock:
                    capture = self._state["capture"]
                    capture["error"] = message[:300]
                    if capture["captured"] == 0:
                        capture["status"] = "error"

    def _capture_stdout(
        self, process: subprocess.Popen[str], target_address: str
    ) -> None:
        if process.stdout is None:
            return
        for raw_line in process.stdout:
            if self._capture_stop_event.is_set():
                break
            packet = self._decode_tshark_line(raw_line.rstrip("\r\n"), target_address)
            if packet is None:
                continue
            with self._lock:
                capture = self._state["capture"]
                capture["captured"] += 1
                capture["packets"].append(packet)
                capture["packets"] = capture["packets"][-16:]

        return_code = process.wait()
        with self._lock:
            if self._capture_process is process:
                self._capture_process = None
            capture = self._state["capture"]
            if capture["status"] in {"starting", "capturing"}:
                if return_code == 0 or self._capture_stop_event.is_set():
                    capture["status"] = (
                        "complete" if capture["captured"] else "idle"
                    )
                else:
                    capture["status"] = "error"
                    capture["error"] = capture["error"] or (
                        f"tshark exited with code {return_code}."
                    )

    @staticmethod
    def _decode_tshark_line(
        line: str, target_address: str
    ) -> dict[str, Any] | None:
        try:
            values = next(csv.reader([line], delimiter="\t", quotechar='"'))
        except (csv.Error, StopIteration):
            return None
        if len(values) < len(TSHARK_FIELDS):
            values.extend([""] * (len(TSHARK_FIELDS) - len(values)))
        fields = dict(zip(TSHARK_FIELDS, values))

        payload_text = fields["udp.payload"]
        compact_hex = re.sub(r"[^0-9A-Fa-f]", "", payload_text)
        if len(compact_hex) % 2:
            compact_hex = compact_hex[:-1]
        try:
            application_bytes = bytes.fromhex(compact_hex)
        except ValueError:
            application_bytes = b""

        header: PacketHeader | None = None
        if len(application_bytes) >= HEADER_BYTES:
            try:
                header = PacketHeader.unpack(application_bytes)
            except ValueError:
                header = None

        def integer(name: str) -> int:
            try:
                return int(fields[name], 0)
            except (TypeError, ValueError):
                return 0

        epoch = finite_float(fields["frame.time_epoch"])
        timestamp = (
            datetime.fromtimestamp(epoch, timezone.utc)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z")
            if epoch
            else utc_timestamp()
        )
        direction = "TX" if fields["ip.dst"] == target_address else "RX"
        checksum_status = {
            "0": "Bad",
            "1": "Good",
            "2": "Unverified",
            "3": "Not present",
        }.get(fields["udp.checksum.status"], fields["udp.checksum.status"] or "Unknown")

        route_scope: dict[str, Any] | None = None
        payload_bytes = b""
        if header is not None:
            flag_names = []
            if header.flags & FLAG_ECHO:
                flag_names.append("ECHO")
            if header.flags & FLAG_ACK:
                flag_names.append("ACK")
            unknown_flags = header.flags & ~(FLAG_ECHO | FLAG_ACK)
            if unknown_flags:
                flag_names.append(f"0x{unknown_flags:02X}")
            payload_bytes = application_bytes[HEADER_BYTES:]
            route_scope = {
                "magic": f"0x{header.magic:08X}",
                "sequence": header.sequence,
                "route": header.route,
                "routeName": ROUTE_DESCRIPTIONS.get(header.route, "Unknown"),
                "flags": header.flags,
                "flagNames": flag_names or ["NONE"],
                "headerBytes": header.header_bytes,
                "payloadBytes": header.payload_bytes,
                "hostTxNs": str(header.host_tx_ns),
                "boardProcCycles": str(header.board_proc_cycles),
            }

        sequence = route_scope["sequence"] if route_scope else "?"
        route = f"R{route_scope['route']}" if route_scope else "UDP"
        return {
            "number": integer("frame.number"),
            "timestamp": timestamp,
            "direction": direction,
            "summary": f"{direction} {route} sequence {sequence}",
            "wireBytes": integer("frame.len"),
            "ethernet": {
                "source": fields["eth.src"],
                "destination": fields["eth.dst"],
                "type": fields["eth.type"],
                "headerBytes": 14,
            },
            "ipv4": {
                "source": fields["ip.src"],
                "destination": fields["ip.dst"],
                "totalBytes": integer("ip.len"),
                "ttl": integer("ip.ttl"),
                "protocol": 17,
                "headerBytes": 20,
            },
            "udp": {
                "sourcePort": integer("udp.srcport"),
                "destinationPort": integer("udp.dstport"),
                "lengthBytes": integer("udp.length"),
                "checksum": checksum_status,
                "headerBytes": 8,
            },
            "routeScope": route_scope,
            "applicationBytes": len(application_bytes),
            "rawHex": hex_preview(application_bytes),
            "rawTruncated": len(application_bytes) > 96,
            "payloadHex": hex_preview(payload_bytes, 64),
            "payloadTruncated": len(payload_bytes) > 64,
        }

    def _stop_capture(self) -> None:
        self._capture_stop_event.set()
        with self._lock:
            process = self._capture_process
            output_thread = self._capture_thread
            stderr_thread = self._capture_stderr_thread

        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=1.5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=1.0)

        current = threading.current_thread()
        for thread in (output_thread, stderr_thread):
            if thread is not None and thread is not current and thread.is_alive():
                thread.join(timeout=1.0)

        with self._lock:
            if self._capture_process is process:
                self._capture_process = None
            self._capture_thread = None
            self._capture_stderr_thread = None
            capture = self._state["capture"]
            if capture["status"] in {"starting", "capturing"}:
                capture["status"] = (
                    "complete" if capture["captured"] else "idle"
                )
    def _validate(self, payload: dict[str, Any]) -> dict[str, Any]:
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

        capture_enabled = bool(payload.get("captureEnabled", True))
        capture_interface = str(payload.get("captureInterface", "auto")).strip()
        valid_capture_interfaces = {"auto"} | {
            item["id"] for item in self._capture_interfaces
        }
        if capture_interface not in valid_capture_interfaces:
            raise ValueError("captureInterface is not available")

        return {
            "engine": engine,
            "address": address,
            "port": port,
            "route": route_value,
            "payloadBytes": payload_bytes,
            "count": count,
            "rateMbps": rate_mbps,
            "echo": bool(payload.get("echo", True)),
            "captureEnabled": capture_enabled,
            "captureInterface": capture_interface,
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
                for key in (
                    "route",
                    "payloadBytes",
                    "count",
                    "rateMbps",
                    "echo",
                    "captureEnabled",
                    "captureInterface",
                )
            }
            self._state["capture"]["enabled"] = config["captureEnabled"]
            if not config["captureEnabled"]:
                self._state["capture"]["status"] = "disabled"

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

            if config["captureEnabled"]:
                self._start_capture(config)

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
        self._stop_capture()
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
            # Allow line-buffered tshark output to reach the decoder. This wait
            # occurs after the measured transmit interval.
            time.sleep(0.20)
            self._stop_capture()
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
                    "captureAvailable": state["capture"]["available"],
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
    parser.add_argument(
        "--tshark-exe",
        type=Path,
        default=None,
        help="optional path to Wireshark tshark.exe",
    )
    parser.add_argument("--open", action="store_true", help="open the local dashboard")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    controller = DemoController(args.native_exe, args.tshark_exe)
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

