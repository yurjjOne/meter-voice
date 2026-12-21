"""Джерела вимірів. Усі мають однаковий інтерфейс MeterSource, тому решта програми
не знає, звідки прийшло значення: зі справжнього приладу, з файлу чи з емулятора
(поліморфізм).

Що відбувається після під'єднання MT-1820:
  1. Windows ставить драйвер USB-перетворювача, у «Диспетчері пристроїв» з'являється
     віртуальний COM-порт (наприклад COM5).
  2. На приладі треба утримати кнопку RS232/REL понад 2 с, на екрані з'явиться RS232.
  3. Після цього прилад сам, без запитів, потоком надсилає пакет на кожен вимір,
     приблизно 3 рази на секунду (2400 бод, 14 байт). Файлів він не створює:
     таблицю пише наша програма.
"""
import threading
import time
from abc import ABC, abstractmethod
from typing import Iterator, List, Optional

from src.acquisition.fs9922 import BAUDRATE, Reading, iter_packets, parse_packet


class MeterSource(ABC):
    """Базовий клас: відкрити, по черзі віддавати виміри, закрити."""

    name = "джерело"

    def __init__(self) -> None:
        self._stop = threading.Event()

    @abstractmethod
    def open(self) -> None:
        ...

    @abstractmethod
    def readings(self) -> Iterator[Reading]:
        ...

    def close(self) -> None:
        self._stop.set()

    @property
    def stopped(self) -> bool:
        return self._stop.is_set()

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, *exc):
        self.close()


class SerialMeterSource(MeterSource):
    """Справжній прилад на COM-порту."""

    def __init__(self, port: str) -> None:
        super().__init__()
        self.port = port
        self.name = port
        self._serial = None

    def open(self) -> None:
        import serial  # pyserial

        self._serial = serial.Serial(self.port, BAUDRATE, bytesize=8, parity="N",
                                     stopbits=1, timeout=1)
        # У кабелях з оптопарою живлення йде від DTR; для USB-версії не заважає
        self._serial.dtr = True
        self._serial.rts = False

    def readings(self) -> Iterator[Reading]:
        stream = _StoppableStream(self._serial, self._stop)
        for r in iter_packets(stream):
            yield r

    def close(self) -> None:
        super().close()
        if self._serial is not None:
            self._serial.close()


class FileMeterSource(MeterSource):
    """Запис сирих байтів у файлі (наприклад, знятий з приладу на парі)."""

    def __init__(self, path: str, delay: float = 0.0) -> None:
        super().__init__()
        self.path = path
        self.delay = delay
        self.name = path
        self._f = None

    def open(self) -> None:
        self._f = open(self.path, "rb")

    def readings(self) -> Iterator[Reading]:
        for r in iter_packets(self._f):
            if self._stop.is_set():
                return
            yield r
            if self.delay:
                time.sleep(self.delay)

    def close(self) -> None:
        super().close()
        if self._f is not None:
            self._f.close()


class EmulatedMeterSource(MeterSource):
    """Вбудований емулятор: ті самі пакети, що й у приладу, без заліза і COM-порту."""

    def __init__(self, mode: str = "temp", interval: float = 0.33) -> None:
        super().__init__()
        self.mode = mode
        self.interval = interval
        self.name = "емулятор ({})".format(mode)

    def open(self) -> None:
        pass

    def readings(self) -> Iterator[Reading]:
        from src.emulator.fake_meter import packets

        for pkt in packets(self.mode, self.interval):
            if self._stop.is_set():
                return
            yield parse_packet(pkt)
            time.sleep(self.interval)


class _StoppableStream:
    """Обгортка над serial.Serial: read() повертає b'' після close(), щоб потік завершився."""

    def __init__(self, ser, stop: threading.Event) -> None:
        self._ser = ser
        self._stop = stop

    def read(self, n: int = 1) -> bytes:
        while not self._stop.is_set():
            try:
                b = self._ser.read(n)
            except Exception:
                return b""
            if b:
                return b
        return b""


def list_ports() -> List[str]:
    """COM-порти, які зараз є в системі."""
    try:
        from serial.tools import list_ports as lp
    except ImportError:
        return []
    return [p.device for p in lp.comports()]


def make_source(spec: str) -> MeterSource:
    """'COM3' -> прилад, 'emu' / 'emu:volt' -> емулятор, шлях до .bin -> файл."""
    if spec.startswith("emu"):
        mode = spec.split(":", 1)[1] if ":" in spec else "temp"
        return EmulatedMeterSource(mode)
    if spec.lower().endswith((".bin", ".raw")):
        return FileMeterSource(spec, delay=0.33)
    return SerialMeterSource(spec)
