import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "host"))

from packet_protocol import (  # noqa: E402
    FLAG_ACK,
    FLAG_ECHO,
    HEADER_BYTES,
    MAGIC,
    PacketHeader,
    make_payload,
)


class PacketProtocolTests(unittest.TestCase):
    def test_header_round_trip(self):
        original = PacketHeader(
            sequence=0x12345678,
            route=2,
            flags=FLAG_ECHO | FLAG_ACK,
            payload_bytes=1400,
            host_tx_ns=123456789012345,
            board_proc_cycles=998877,
        )
        encoded = original.pack()
        self.assertEqual(len(encoded), HEADER_BYTES)
        self.assertEqual(PacketHeader.unpack(encoded), original)

    def test_header_is_little_endian_pktr(self):
        encoded = PacketHeader(sequence=1, route=0).pack()
        self.assertEqual(encoded[:4], MAGIC.to_bytes(4, "little"))
        self.assertEqual(encoded[4:8], b"\x01\x00\x00\x00")

    def test_payload_pattern_is_reproducible(self):
        self.assertEqual(make_payload(0x04030201, 7), b"\x01\x02\x03\x04\x01\x02\x03")

    def test_bad_magic_is_rejected(self):
        encoded = bytearray(PacketHeader(sequence=0, route=0).pack())
        encoded[0] ^= 0xFF
        with self.assertRaisesRegex(ValueError, "bad magic"):
            PacketHeader.unpack(encoded)

    def test_bad_route_is_rejected(self):
        encoded = PacketHeader(sequence=0, route=9).pack()
        with self.assertRaisesRegex(ValueError, "bad route"):
            PacketHeader.unpack(encoded)


if __name__ == "__main__":
    unittest.main()
