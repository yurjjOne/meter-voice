import io
import unittest

from src.acquisition.fs9922 import build_packet, iter_packets, packet_valid, parse_packet


class TestFS9922(unittest.TestCase):
    def test_temperature_like_photo(self):
        pkt = build_packet(21.0, "celsius", decimals=1, extra_flags=["auto"])
        self.assertEqual(len(pkt), 14)
        self.assertEqual(pkt[:7], b"+0210 4")
        r = parse_packet(pkt)
        self.assertEqual(str(r), "21 °C")
        self.assertIn("auto", r.flags)

    def test_negative_dc_volts(self):
        r = parse_packet(build_packet(-1.234, "volt", decimals=3, extra_flags=["dc"]))
        self.assertAlmostEqual(r.value, -1.234)
        self.assertEqual(r.mode, "DC")
        self.assertEqual(str(r), "-1.234 В")

    def test_kilo_ohm_si(self):
        r = parse_packet(build_packet(4.70, "ohm", "kilo", decimals=2))
        self.assertEqual(str(r), "4.7 кОм")
        self.assertAlmostEqual(r.si_value, 4700)

    def test_overload(self):
        r = parse_packet(build_packet(None, "ohm"))
        self.assertTrue(r.overload)
        self.assertEqual(str(r), "OL")

    def test_invalid(self):
        self.assertFalse(packet_valid(b"x" * 14))
        bad = bytearray(build_packet(1.0, "volt", decimals=1, extra_flags=["dc", "ac"]))
        self.assertFalse(packet_valid(bytes(bad)))

    def test_stream_resync(self):
        data = b"\x00garbage\r\n" + build_packet(1.5, "volt", decimals=1) + build_packet(2.5, "volt", decimals=1)
        values = [r.value for r in iter_packets(io.BytesIO(data))]
        self.assertEqual(values, [1.5, 2.5])


if __name__ == "__main__":
    unittest.main()
