import csv
import io
import os
import tempfile
import unittest

from src.acquisition.fs9922 import build_packet
from src.acquisition.sources import FileMeterSource, make_source, EmulatedMeterSource, SerialMeterSource
from src.core import MeterSession
from src.speech.policy import SpeechPolicy
from src.speech.speakers import ConsoleSpeaker


class TestSession(unittest.TestCase):
    def test_file_to_csv_and_speech(self):
        tmp = tempfile.mkdtemp()
        raw = os.path.join(tmp, "demo.bin")
        with open(raw, "wb") as f:
            for v in (21.0, 21.0, 21.5, 21.5):
                f.write(build_packet(v, "celsius", decimals=1))
        spk = ConsoleSpeaker(stream=io.StringIO())
        s = MeterSession(FileMeterSource(raw), spk, lang="sk",
                         policy=SpeechPolicy("change", min_gap=0), out_dir=tmp, out_format="csv")
        s.source.open()
        path = s.toggle_recording()
        said = [s.handle(r) for r in s.source.readings()]
        s.stop()
        self.assertEqual([x for x in said if x], ["21 stupňov Celzia", "21,5 stupňa Celzia"])
        with open(path, encoding="utf-8-sig") as f:
            rows = list(csv.reader(f, delimiter=";"))
        self.assertEqual(rows[0], ["№ виміру", "Дата", "Час", "Час від початку, с", "Температура, °C", "Примітка"])
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[3][0], "3")
        self.assertEqual(rows[3][4], "21,5")

    def test_make_source(self):
        self.assertIsInstance(make_source("emu:volt"), EmulatedMeterSource)
        self.assertIsInstance(make_source("COM5"), SerialMeterSource)
        self.assertIsInstance(make_source("x.bin"), FileMeterSource)

    def test_emulator_source(self):
        src = EmulatedMeterSource("volt", interval=0)
        src.open()
        it = src.readings()
        r = next(it)
        src.close()
        self.assertEqual(r.unit, "В")
        self.assertEqual(r.mode, "DC")



class TestDisconnect(unittest.TestCase):
    def test_end_of_stream_reports_error(self):
        import time
        tmp = tempfile.mkdtemp()
        raw = os.path.join(tmp, "short.bin")
        with open(raw, "wb") as f:
            f.write(build_packet(1.0, "volt", decimals=1))
        s = MeterSession(FileMeterSource(raw), ConsoleSpeaker(stream=io.StringIO()), out_dir=tmp)
        s.start()
        s._thread.join(2)
        got = []
        s.poll(lambda r, said: got.append(r))
        self.assertEqual(got[-1], None)
        self.assertTrue(s.error)
        s.stop()

if __name__ == "__main__":
    unittest.main()
