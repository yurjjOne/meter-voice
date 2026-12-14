import unittest

from src.acquisition.fs9922 import build_packet, parse_packet
from src.speech.phrases import phrase
from src.speech.policy import SpeechPolicy


def R(value, unit, prefix=None, decimals=1, extra=None):
    return parse_packet(build_packet(value, unit, prefix, decimals, extra))


class TestPhrases(unittest.TestCase):
    def test_sk_temperature(self):
        self.assertEqual(phrase(R(21.3, "celsius"), "sk"), "21,3 stupňa Celzia")
        self.assertEqual(phrase(R(21.0, "celsius", decimals=0), "sk"), "21 stupňov Celzia")
        self.assertEqual(phrase(R(1.0, "celsius", decimals=0), "sk"), "1 stupeň Celzia")
        self.assertEqual(phrase(R(3.0, "celsius", decimals=0), "sk"), "3 stupne Celzia")

    def test_uk_plurals(self):
        self.assertEqual(phrase(R(21.0, "volt", decimals=0), "uk"), "21 вольт")
        self.assertEqual(phrase(R(22.0, "volt", decimals=0), "uk"), "22 вольти")
        self.assertEqual(phrase(R(11.0, "volt", decimals=0), "uk"), "11 вольт")
        self.assertEqual(phrase(R(1.5, "volt"), "uk"), "1,5 вольта")
        self.assertEqual(phrase(R(21.0, "celsius", decimals=0), "uk"), "21 градус Цельсія")

    def test_prefix_and_minus(self):
        self.assertEqual(phrase(R(4.7, "ohm", "kilo"), "sk"), "4,7 kiloohmu")
        self.assertEqual(phrase(R(-1.25, "volt", "milli", 2, ["dc"]), "uk", with_mode=True),
                         "мінус 1,25 мілівольта постійна")
        self.assertEqual(phrase(R(2.5, "volt", extra=["ac"]), "en", with_mode=True), "2.5 volts AC")

    def test_overload(self):
        self.assertEqual(phrase(R(None, "ohm"), "sk"), "preťaženie")


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class TestPolicy(unittest.TestCase):
    def test_change_needs_stable_value(self):
        clk = FakeClock()
        p = SpeechPolicy("change", stable_count=2, min_gap=0, clock=clk)
        seq = [21.0, 21.0, 21.0, 21.3, 21.4, 21.4, 21.4]
        spoken = []
        for v in seq:
            clk.t += 0.33
            if p.should_speak(R(v, "celsius")):
                spoken.append(v)
        self.assertEqual(spoken, [21.0, 21.4])

    def test_interval(self):
        clk = FakeClock()
        p = SpeechPolicy("interval", interval=5, clock=clk)
        n = 0
        for _ in range(60):  # 20 секунд по 0,33 с
            clk.t += 1 / 3
            n += p.should_speak(R(21.0, "celsius"))
        self.assertEqual(n, 4)

    def test_key_mode_silent(self):
        p = SpeechPolicy("key")
        self.assertFalse(p.should_speak(R(21.0, "celsius")))


if __name__ == "__main__":
    unittest.main()


class TestDisplay(unittest.TestCase):
    def test_display(self):
        from src.speech.phrases import display_text
        self.assertEqual(display_text(R(21.6, "celsius"), "sk"), "21,6 °C")
        self.assertEqual(display_text(R(4.7, "ohm", "kilo"), "sk"), "4,7 kΩ")
        self.assertEqual(display_text(R(4.7, "ohm", "kilo"), "uk"), "4,7 кОм")
        self.assertEqual(display_text(R(-1.5, "volt"), "en"), "-1.5 V")
        self.assertEqual(display_text(R(None, "ohm"), "sk"), "OL")
