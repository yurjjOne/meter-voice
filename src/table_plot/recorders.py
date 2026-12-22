"""Збереження вимірів. Формат обирає користувач: XLSX (таблиця Excel з готовим графіком,
потрібен openpyxl) або CSV (відкривається в Excel і будь-якій таблиці). Спільний інтерфейс
Recorder (поліморфізм).

Як оформлено таблицю (за стандартним оформленням технічних таблиць):
- одиниця виміру стоїть у заголовку колонки («Напруга, В»), окремої колонки з одиницями немає;
- дата і час в окремих колонках, поруч номер виміру і час від початку запису в секундах;
- якщо під час запису перемкнули величину (вольти → оми), вона йде окремим рядом:
  в XLSX на окремий аркуш зі своїм графіком, у CSV окремим блоком зі своїм заголовком;
- якщо прилад сам змінив діапазон (мВ → В), значення перераховуються в одиниці першого
  виміру ряду, щоб одиниця в колонці не змінювалась.
"""
import csv
import datetime
import os
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Tuple

from src.acquisition.fs9922 import Reading

# Як називається величина для кожної одиниці приладу
QUANTITY = {
    "В": "Напруга",
    "А": "Сила струму",
    "Ом": "Опір",
    "Гц": "Частота",
    "Ф": "Ємність",
    "°C": "Температура",
    "°F": "Температура",
    "%": "Коефіцієнт заповнення",
    "hFE": "Коефіцієнт підсилення",
}
_MODE_WORD = {"DC": "постійна", "AC": "змінна"}
_PREFIX_MULT = {"": 1.0, "н": 1e-9, "мк": 1e-6, "м": 1e-3, "к": 1e3, "М": 1e6}

COL_NUMBER = "№ виміру"
COL_DATE = "Дата"
COL_TIME = "Час"
COL_ELAPSED = "Час від початку, с"
COL_NOTE = "Примітка"


class Series:
    """Один ряд вимірів однієї величини (наприклад, постійна напруга у вольтах)."""

    def __init__(self, first: Reading) -> None:
        self.key = series_key(first)
        self.unit = first.prefix + first.unit if first.unit else ""
        self._mult = _PREFIX_MULT.get(first.prefix, 1.0)
        name = QUANTITY.get(first.unit, "Значення")
        if first.mode and first.unit in ("В", "А"):
            name += " ({})".format(_MODE_WORD[first.mode])
        self.name = name
        self.count = 0

    @property
    def title(self) -> str:
        """Заголовок колонки і підпис осі: «що вимірюємо, одиниця»."""
        return "{}, {}".format(self.name, self.unit) if self.unit else self.name

    def value(self, r: Reading) -> Optional[float]:
        """Значення в одиницях ряду (якщо прилад перемкнув діапазон, перераховуємо)."""
        if r.value is None:
            return None
        v = r.value * _PREFIX_MULT.get(r.prefix, 1.0) / self._mult
        return float("{:.6g}".format(v))


def series_key(r: Reading) -> Tuple[str, str]:
    return (r.unit, r.mode)


def header(s: Series) -> List[str]:
    return [COL_NUMBER, COL_DATE, COL_TIME, COL_ELAPSED, s.title, COL_NOTE]


class Recorder(ABC):
    extension = ""

    def __init__(self, path: str) -> None:
        self.path = path
        self.count = 0
        self._start = None  # type: Optional[datetime.datetime]
        self._series = {}  # type: Dict[Tuple[str, str], Series]
        self._current = None  # type: Optional[Series]

    def add(self, reading: Reading, when: Optional[datetime.datetime] = None) -> None:
        t = when or datetime.datetime.now()
        if self._start is None:
            self._start = t
        key = series_key(reading)
        s = self._series.get(key)
        if s is None:
            s = self._series[key] = Series(reading)
        new_block = s is not self._current
        self._current = s
        s.count += 1
        self.count += 1
        elapsed = round((t - self._start).total_seconds(), 2)
        note = "перевантаження (OL)" if reading.overload else ""
        self._write(s, new_block, [s.count, t.date(), t.time().replace(microsecond=t.microsecond // 1000 * 1000),
                                   elapsed, s.value(reading), note])

    @abstractmethod
    def _write(self, s: Series, new_block: bool, row: list) -> None:
        ...

    @abstractmethod
    def close(self) -> None:
        ...


class CsvRecorder(Recorder):
    """Пише рядок одразу, тож дані не пропадуть, навіть якщо програму закриють.
    Роздільник ';', кома в числах і кодування utf-8-sig: так Excel з українськими/словацькими
    налаштуваннями відкриває файл подвійним кліком без майстра імпорту."""

    extension = ".csv"

    def __init__(self, path: str) -> None:
        super().__init__(path)
        self._f = open(path, "w", newline="", encoding="utf-8-sig")
        self._w = csv.writer(self._f, delimiter=";")

    def _write(self, s: Series, new_block: bool, row: list) -> None:
        if new_block:
            if self.count > 1:
                self._w.writerow([])
            self._w.writerow(header(s))
        n, d, t, elapsed, value, note = row
        self._w.writerow([n, d.strftime("%d.%m.%Y"), t.strftime("%H:%M:%S.%f")[:-3],
                          _comma(elapsed), _comma(value), note])
        self._f.flush()

    def close(self) -> None:
        self._f.close()


def _comma(x) -> str:
    return "" if x is None else str(x).replace(".", ",")


class XlsxRecorder(Recorder):
    """Таблиця Excel: кожна величина на своєму аркуші з точковим графіком «значення від
    часу». Точковий графік враховує справжні проміжки між вимірами. Файл перезаписується
    кожні SAVE_EVERY вимірів і при зупинці запису, щоб дані не пропали."""

    extension = ".xlsx"
    SAVE_EVERY = 30

    def __init__(self, path: str) -> None:
        super().__init__(path)
        import openpyxl  # noqa: F401  (перевіряємо, що встановлено)
        self._rows = {}  # type: Dict[Tuple[str, str], List[list]]

    def _write(self, s: Series, new_block: bool, row: list) -> None:
        self._rows.setdefault(s.key, []).append(row)
        if self.count % self.SAVE_EVERY == 0:
            self._save(quiet=True)

    def close(self) -> None:
        self._save(quiet=False)

    def _save(self, quiet: bool) -> None:
        try:
            self.build_workbook().save(self.path)
        except OSError:
            if not quiet:  # файл відкрито в Excel — проміжне збереження пропускаємо
                raise

    def build_workbook(self):
        from openpyxl import Workbook

        wb = Workbook()
        wb.remove(wb.active)
        used = set()
        for key, rows in self._rows.items():
            s = self._series[key]
            ws = wb.create_sheet(_sheet_name(s.title, used))
            ws.append(header(s))
            for row in rows:
                ws.append(row)
            for r in range(2, len(rows) + 2):
                ws.cell(r, 2).number_format = "DD.MM.YYYY"
                ws.cell(r, 3).number_format = "HH:MM:SS.000"
            for col, width in zip("ABCDEF", (10, 12, 14, 18, max(16, len(s.title) + 2), 20)):
                ws.column_dimensions[col].width = width
            ws.freeze_panes = "A2"
            if len(rows) > 1:
                ws.add_chart(_chart(ws, s, len(rows)), "H2")
        if not self._rows:
            wb.create_sheet("Виміри").append(["Вимірів немає"])
        return wb


def _chart(ws, s: Series, n: int):
    """Точковий графік з лініями і маркерами: X — час від початку (колонка D),
    Y — значення (колонка E). Підписи осей — «що вимірюємо, одиниця»."""
    from openpyxl.chart import Reference, ScatterChart, Series as ChartSeries

    ch = ScatterChart()
    ch.title = s.name
    ch.style = 13
    ch.scatterStyle = "lineMarker"
    ch.x_axis.title = COL_ELAPSED
    ch.y_axis.title = s.title
    ch.x_axis.delete = False
    ch.y_axis.delete = False
    ch.legend = None
    ch.width, ch.height = 18, 10
    x = Reference(ws, min_col=4, min_row=2, max_row=n + 1)
    y = Reference(ws, min_col=5, min_row=1, max_row=n + 1)
    ser = ChartSeries(y, x, title_from_data=True)
    ser.marker.symbol = "circle"
    ser.marker.size = 5
    ser.smooth = False  # пряма між точками, без «згладжування», яке вигадує значення
    ch.series.append(ser)
    return ch


def _sheet_name(title: str, used: set) -> str:
    base = "".join("-" if c in '[]:*?/\\' else c for c in title)[:28]
    name, i = base, 2
    while name in used:
        name = "{} {}".format(base, i)
        i += 1
    used.add(name)
    return name


FORMATS = {"xlsx": XlsxRecorder, "csv": CsvRecorder}


def new_recorder(folder: str, fmt: str = "xlsx") -> Recorder:
    cls = FORMATS[fmt]
    os.makedirs(folder, exist_ok=True)
    name = "vymiry_" + datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    try:
        return cls(os.path.join(folder, name + cls.extension))
    except ImportError:  # немає openpyxl — пишемо CSV, щоб запис не зламався
        return CsvRecorder(os.path.join(folder, name + CsvRecorder.extension))
