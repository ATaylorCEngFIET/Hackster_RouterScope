"""Wire-format helpers shared by the VEK385 UDP sender and tests."""

from __future__ import annotations

from dataclasses import dataclass
import struct

MAGIC = 0x504B5452
HEADER_BYTES = 32
UDP_PORT = 5001
MAX_PAYLOAD_BYTES = 1440
FLAG_ECHO = 0x01
FLAG_ACK = 0x80

ROUTE_NAMES = {
    0: "PL BRAM",
    1: "LPDDR5X/XRAM",
    2: "software CRC",
    3: "drop",
}

HEADER = struct.Struct("<IIBBHIQQ")
assert HEADER.size == HEADER_BYTES


@dataclass(frozen=True)
class PacketHeader:
    sequence: int
    route: int
    flags: int = 0
    payload_bytes: int = 0
    host_tx_ns: int = 0
    board_proc_cycles: int = 0
    magic: int = MAGIC
    header_bytes: int = HEADER_BYTES

    def pack(self) -> bytes:
        return HEADER.pack(
            self.magic,
            self.sequence & 0xFFFFFFFF,
            self.route & 0xFF,
            self.flags & 0xFF,
            self.header_bytes,
            self.payload_bytes,
            self.host_tx_ns,
            self.board_proc_cycles,
        )

    @classmethod
    def unpack(cls, value: bytes) -> "PacketHeader":
        if len(value) < HEADER_BYTES:
            raise ValueError(f"header is {len(value)} bytes, expected {HEADER_BYTES}")
        magic, sequence, route, flags, header_bytes, payload_bytes, tx_ns, cycles = (
            HEADER.unpack_from(value)
        )
        header = cls(
            sequence=sequence,
            route=route,
            flags=flags,
            payload_bytes=payload_bytes,
            host_tx_ns=tx_ns,
            board_proc_cycles=cycles,
            magic=magic,
            header_bytes=header_bytes,
        )
        header.validate()
        return header

    def validate(self) -> None:
        if self.magic != MAGIC:
            raise ValueError(f"bad magic 0x{self.magic:08x}")
        if self.header_bytes != HEADER_BYTES:
            raise ValueError(f"bad header length {self.header_bytes}")
        if self.route not in ROUTE_NAMES:
            raise ValueError(f"bad route {self.route}")
        if not 0 <= self.payload_bytes <= MAX_PAYLOAD_BYTES:
            raise ValueError(f"bad payload length {self.payload_bytes}")


def make_payload(sequence: int, size: int) -> bytes:
    if not 0 <= size <= MAX_PAYLOAD_BYTES:
        raise ValueError(f"payload size must be 0..{MAX_PAYLOAD_BYTES}")
    seed = sequence.to_bytes(4, "little")
    return (seed * ((size + 3) // 4))[:size]
