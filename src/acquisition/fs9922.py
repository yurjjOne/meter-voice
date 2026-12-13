"""Розбір пакетів мультиметра з чипом FS9922-DMM4 (Pro'sKit MT-1820, імовірно).

Пакет: 14 байт, 2400 бод, 8N1.
  [0]    знак '+' або '-'
  [1:5]  4 цифри ASCII ('?0:?' = перевантаження, на екрані "0.L")
  [5]    пробіл
  [6]    кома: '0' -> x1, '1' -> x0.001, '2' -> x0.01, '4' -> x0.1
  [7:11] байти статусу (режим, множник, одиниці)
  [11]   шкала (bargraph)
  [12:14] '\\r\\n'

Біти статусу взято з libsigrok (src/dmm/fs9922.c): у даташиті таблиці
з помилками, а sigrok перевірено на справжніх приладах.
Код сумісний з Python 3.8, бо це остання версія для Windows 7.
"""
from dataclasses import dataclass, field
from typing import List, Optional

PACKET_SIZE = 14
BAUDRATE = 2400

_DP = {"0": 1, "1": 0.001, "2": 0.01, "4": 0.1}

# (байт, біт, назва)
_FLAGS = [
    (7, 5, "auto"), (7, 4, "dc"), (7, 3, "ac"), (7, 2, "rel"), (7, 1, "hold"), (7, 0, "bpn"),
    (8, 7, "z1"), (8, 6, "z2"), (8, 5, "max"), (8, 4, "min"), (8, 3, "apo"), (8, 2, "bat"), (8, 1, "nano"), (8, 0, "z3"),
    (9, 7, "micro"), (9, 6, "milli"), (9, 5, "kilo"), (9, 4, "mega"), (9, 3, "beep"), (9, 2, "diode"), (9, 1, "percent"), (9, 0, "z4"),
    (10, 7, "volt"), (10, 6, "ampere"), (10, 5, "ohm"), (10, 4, "hfe"), (10, 3, "hertz"), (10, 2, "farad"), (10, 1, "celsius"), (10, 0, "fahrenheit"),
]
_FLAG_POS = {name: (byte, bit) for byte, bit, name in _FLAGS}

_PREFIX = {"nano": ("н", 1e-9), "micro": ("мк", 1e-6), "milli": ("м", 1e-3), "kilo": ("к", 1e3), "mega": ("М", 1e6)}
_UNIT = {"volt": "В", "ampere": "А", "ohm": "Ом", "hertz": "Гц", "farad": "Ф",
         "celsius": "°C", "fahrenheit": "°F", "percent": "%", "hfe": "hFE"}


@dataclass
class Reading:
    value: Optional[float]          # число як на екрані (None = перевантаження, OL)
    prefix: str                     # "к", "м", ... або ""
    unit: str                       # "В", "Ом", "°C", ...
    flags: List[str] = field(default_factory=list)

    @property
    def overload(self) -> bool:
        return self.value is None

    @property
    def si_value(self) -> Optional[float]:
        if self.value is None:
            return None
        for name, (_, mult) in _PREFIX.items():
            if name in self.flags:
                return self.value * mult
        return self.value

    @property
    def mode(self) -> str:
        if "ac" in self.flags:
            return "AC"
        if "dc" in self.flags:
            return "DC"
        return ""

    def __str__(self) -> str:
        if self.overload:
            return "OL"
        return "{} {}{}".format(_fmt(self.value), self.prefix, self.unit).strip()


def _fmt(x: float) -> str:
    s = "{:.3f}".format(x).rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def packet_valid(buf: bytes) -> bool:
    if len(buf) != PACKET_SIZE or buf[0:1] not in (b"+", b"-") or buf[12:14] != b"\r\n":
        return False
    flags = decode_flags(buf)
    if sum(f in flags for f in _PREFIX) > 1:
        return False
    if sum(f in flags for f in _UNIT) > 1:
        return False
    if "ac" in flags and "dc" in flags:
        return False
    return True


def decode_flags(buf: bytes) -> List[str]:
    return [name for byte, bit, name in _FLAGS if buf[byte] & (1 << bit)]


def parse_packet(buf: bytes) -> Reading:
    if not packet_valid(buf):
        raise ValueError("невалідний пакет: {!r}".format(buf))
    flags = decode_flags(buf)
    prefix = next((_PREFIX[f][0] for f in _PREFIX if f in flags), "")
    unit = next((_UNIT[f] for f in _UNIT if f in flags), "")
    digits = buf[1:5].decode("ascii")
    if digits == "?0:?":
        return Reading(None, prefix, unit, flags)
    if not digits.isdigit():
        raise ValueError("невідомі цифри: {!r}".format(digits))
    dp = chr(buf[6])
    if dp not in _DP:
        raise ValueError("невідома кома: {!r}".format(dp))
    value = int(digits) * _DP[dp]
    if buf[0:1] == b"-":
        value = -value
    return Reading(round(value, 4), prefix, unit, flags)


def build_packet(value: Optional[float], unit_flag: str, prefix_flag: Optional[str] = None,
                 decimals: int = 1, extra_flags: Optional[List[str]] = None) -> bytes:
    """Зібрати пакет так, як його надіслав би прилад (для емулятора й тестів).

    value=None — перевантаження (OL). decimals: 0, 1, 2 або 3 знаки після коми.
    """
    dp_char = {0: "0", 1: "4", 2: "2", 3: "1"}[decimals]
    if value is None:
        sign, digits = "+", "?0:?"
    else:
        sign = "-" if value < 0 else "+"
        n = int(round(abs(value) * 10 ** decimals))
        if n > 9999:
            raise ValueError("значення не вміщується в 4 цифри")
        digits = "{:04d}".format(n)
    status = bytearray([0, 0, 0, 0])
    for name in [unit_flag] + ([prefix_flag] if prefix_flag else []) + (extra_flags or []):
        byte, bit = _FLAG_POS[name]
        status[byte - 7] |= 1 << bit
    return (sign + digits + " " + dp_char).encode("ascii") + bytes(status) + b"\x00\r\n"


def iter_packets(stream):
    """Читати пакети з потоку байтів (serial.Serial або файл), синхронізуючись по '\\r\\n'."""
    buf = b""
    while True:
        chunk = stream.read(1)
        if not chunk:
            return
        buf += chunk
        if buf.endswith(b"\r\n"):
            if len(buf) >= PACKET_SIZE:
                pkt = buf[-PACKET_SIZE:]
                if packet_valid(pkt):
                    yield parse_packet(pkt)
            buf = b""
