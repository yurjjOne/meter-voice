"""Збереження вимірів. Формат обирає користувач: CSV (відкривається в Excel і будь-якій
таблиці) або XLSX (з готовим графіком, потрібен openpyxl). Спільний інтерфейс
Recorder (поліморфізм)."""
import csv
import datetime
import os
from abc import ABC, abstractmethod
from typing import List, Optional

from src.acquisition.fs9922 import Reading

HEADER = ["Час", "Значення", "Одиниця", "Режим", "Значення (SI)", "Перевантаження"]


def _row(t: datetime.datetime, r: Reading) -> list:
    return [
        t.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
        r.value,
        (r.prefix + r.unit) if r.unit else "",
        r.mode,
        r.si_value,
        "так" if r.overload else "",
    ]


class Recorder(ABC):
    extension = ""

    def __init__(self, path: str) -> None:
        self.path = path
        self.count = 0

    @abstractmethod
    def add(self, reading: Reading, when: Optional[datetime.datetime] = None) -> None:
        ...

    @abstractmethod
    def close(self) -> None:
        ...


class CsvRecorder(Recorder):
    """Пише рядок одразу, тож дані не пропадуть, навіть якщо програму закриють.
    Роздільник ';' і кодування utf-8-sig: так Excel з українськими/словацькими
    налаштуваннями відкриває файл подвійним кліком без майстра імпорту."""

    extension = ".csv"

    def __init__(self, path: str) -> None:
        super().__init__(path)
        self._f = open(path, "w", newline="", encoding="utf-8-sig")
        self._w = csv.writer(self._f, delimiter=";")
        self._w.writerow(HEADER)
        self._f.flush()

    def add(self, reading: Reading, when: Optional[datetime.datetime] = None) -> None:
        row = _row(when or datetime.datetime.now(), reading)
        row[1] = "" if row[1] is None else str(row[1]).replace(".", ",")
        row[4] = "" if row[4] is None else str(row[4]).replace(".", ",")
        self._w.writerow(row)
        self._f.flush()
        self.count += 1

    def close(self) -> None:
        self._f.close()


class XlsxRecorder(Recorder):
    """Таблиця Excel з графіком значення від часу. Записується при закритті."""

    extension = ".xlsx"

    def __init__(self, path: str) -> None:
        super().__init__(path)
        import openpyxl  # noqa: F401  (перевіряємо, що встановлено)
        self._rows = []  # type: List[list]

    def add(self, reading: Reading, when: Optional[datetime.datetime] = None) -> None:
        self._rows.append(_row(when or datetime.datetime.now(), reading))
        self.count += 1

    def close(self) -> None:
        from openpyxl import Workbook
        from openpyxl.chart import LineChart, Reference

        wb = Workbook()
        ws = wb.active
        ws.title = "Виміри"
        ws.append(HEADER)
        for row in self._rows:
            ws.append(row)
        ws.column_dimensions["A"].width = 24
        if len(self._rows) > 1:
            ch = LineChart()
            ch.title = "Виміри"
            ch.y_axis.title = self._rows[0][2] or "значення"
            ch.x_axis.title = "№ виміру"
            ch.add_data(Reference(ws, min_col=2, min_row=1, max_row=len(self._rows) + 1), titles_from_data=True)
            ws.add_chart(ch, "H2")
        wb.save(self.path)


FORMATS = {"csv": CsvRecorder, "xlsx": XlsxRecorder}


def new_recorder(folder: str, fmt: str = "csv") -> Recorder:
    cls = FORMATS[fmt]
    os.makedirs(folder, exist_ok=True)
    name = "vymiry_" + datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S") + cls.extension
    return cls(os.path.join(folder, name))
