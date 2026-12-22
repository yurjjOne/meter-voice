import csv
import datetime
import os
import tempfile
import unittest

from src.acquisition.fs9922 import Reading
from src.table_plot.recorders import CsvRecorder, XlsxRecorder, new_recorder

T0 = datetime.datetime(2026, 12, 22, 10, 0, 0)


def at(sec):
    return T0 + datetime.timedelta(seconds=sec)


def volt(v, prefix=""):
    flags = ["dc", "volt"] + (["milli"] if prefix == "м" else [])
    return Reading(v, prefix, "В", flags)


class TestCsv(unittest.TestCase):
    def test_blocks_per_quantity(self):
        path = os.path.join(tempfile.mkdtemp(), "a.csv")
        rec = CsvRecorder(path)
        rec.add(volt(1.5), at(0))
        rec.add(volt(None), at(1))
        rec.add(Reading(2.2, "к", "Ом", ["ohm", "kilo"]), at(5))
        rec.close()
        with open(path, encoding="utf-8-sig") as f:
            rows = list(csv.reader(f, delimiter=";"))
        self.assertEqual(rows[0][4], "Напруга (постійна), В")
        self.assertEqual(rows[1], ["1", "22.12.2026", "10:00:00.000", "0,0", "1,5", ""])
        self.assertEqual(rows[2][4:], ["", "перевантаження (OL)"])
        self.assertEqual(rows[3], [])
        self.assertEqual(rows[4][4], "Опір, кОм")
        self.assertEqual(rows[5][:4], ["1", "22.12.2026", "10:00:05.000", "5,0"])


class TestXlsx(unittest.TestCase):
    def test_sheets_chart_and_units(self):
        from openpyxl import load_workbook
        from openpyxl.chart import ScatterChart

        path = os.path.join(tempfile.mkdtemp(), "a.xlsx")
        rec = XlsxRecorder(path)
        rec.add(volt(1.5), at(0))
        rec.add(volt(1.6), at(1))
        rec.add(volt(1700, "м"), at(5))      # прилад перемкнув діапазон на мВ
        rec.add(Reading(21.5, "", "°C", ["celsius"]), at(6))
        rec.add(Reading(21.7, "", "°C", ["celsius"]), at(7))
        rec.close()

        wb = load_workbook(path)
        self.assertEqual(wb.sheetnames, ["Напруга (постійна), В", "Температура, °C"])
        ws = wb["Напруга (постійна), В"]
        self.assertEqual([c.value for c in ws[1]],
                         ["№ виміру", "Дата", "Час", "Час від початку, с", "Напруга (постійна), В", "Примітка"])
        self.assertEqual([ws.cell(r, 5).value for r in (2, 3, 4)], [1.5, 1.6, 1.7])
        self.assertEqual([ws.cell(r, 4).value for r in (2, 3, 4)], [0, 1, 5])

        rec2 = XlsxRecorder(path)
        rec2.add(volt(1.5), at(0))
        rec2.add(volt(1.6), at(2))
        chart = rec2.build_workbook().active._charts[0]
        self.assertIsInstance(chart, ScatterChart)
        self.assertEqual(len(chart.series), 1)
        self.assertIn("$D$2:$D$3", chart.series[0].xVal.numRef.f)
        self.assertIn("$E$2:$E$3", chart.series[0].yVal.numRef.f)

    def test_new_recorder_default_is_xlsx(self):
        rec = new_recorder(tempfile.mkdtemp())
        self.assertTrue(rec.path.endswith(".xlsx"))
        rec.close()


if __name__ == "__main__":
    unittest.main()
