"""Regression tests for non-blocking RouteScope performance measurement."""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import time
import unittest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BRIDGE_PATH = PROJECT_ROOT / "dashboard" / "bridge" / "server.py"
NATIVE_EXE = PROJECT_ROOT / "dashboard" / "bin" / "winsock_sender.exe"

SPEC = importlib.util.spec_from_file_location("routescope_bridge", BRIDGE_PATH)
assert SPEC is not None and SPEC.loader is not None
BRIDGE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BRIDGE)


def unused_udp_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class DashboardPerformanceTests(unittest.TestCase):
    def test_python_missing_acks_do_not_gate_transmission(self) -> None:
        controller = BRIDGE.DemoController(NATIVE_EXE)
        config = controller._validate(
            {
                "engine": "python",
                "address": "127.0.0.1",
                "port": unused_udp_port(),
                "route": "0",
                "payloadBytes": 1024,
                "count": 100,
                "rateMbps": 0,
                "echo": True,
            }
        )

        started = time.perf_counter()
        controller._run_python(config)
        wall_seconds = time.perf_counter() - started
        state = controller.snapshot()

        self.assertLess(wall_seconds, 1.0)
        self.assertLess(state["elapsedSeconds"], 0.5)
        self.assertEqual(state["totals"]["sent"], 100)
        self.assertEqual(state["totals"]["acked"], 0)
        self.assertEqual(state["routes"][0]["sent"], 100)
        expected_mbit_s = (
            100 * 1024 * 8 / state["elapsedSeconds"] / 1_000_000
        )
        self.assertAlmostEqual(state["totals"]["mbps"], expected_mbit_s)

    @unittest.skipUnless(
        os.name == "nt" and NATIVE_EXE.is_file(),
        "native WinSock sender is only available in the built Windows workspace",
    )
    def test_winsock_missing_acks_do_not_gate_transmission(self) -> None:
        started = time.perf_counter()
        result = subprocess.run(
            [
                str(NATIVE_EXE),
                "--address",
                "127.0.0.1",
                "--port",
                str(unused_udp_port()),
                "--route",
                "0",
                "--payload-bytes",
                "1024",
                "--count",
                "100",
                "--rate-mbps",
                "0",
                "--echo",
                "--timeout-ms",
                "80",
                "--progress-ms",
                "0",
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=3.0,
        )
        wall_seconds = time.perf_counter() - started
        event = json.loads(result.stdout.strip().splitlines()[-1])

        self.assertLess(wall_seconds, 1.0)
        self.assertLess(event["elapsed_s"], 0.5)
        self.assertEqual(event["sent"], 100)
        self.assertEqual(event["acked"], 0)


if __name__ == "__main__":
    unittest.main()

