"""Емулятор мультиметра MT-1820 (FS9922): надсилає пакети так, як справжній прилад.

Без заліза:
  python -m src.emulator.fake_meter --stdout | xxd          # подивитися сирі байти
  python -m src.emulator.fake_meter --file demo.bin -n 50   # записати у файл для тестів

З віртуальним COM-портом (програма думає, що прилад підключено):
  Windows: com0com створює пару COM10<->COM11
      python -m src.emulator.fake_meter --port COM10
      а програма читає COM11
  macOS/Linux: socat -d -d pty,raw,echo=0 pty,raw,echo=0  (дасть два /dev/ttysXXX)

Режими: temp (°C, як на фото), volt (DC В), ohm (кОм).
"""
import argparse
import math
import random
import sys
import time

from src.acquisition.fs9922 import BAUDRATE, build_packet

MODES = {
    # назва: (одиниця, множник, знаків після коми, функція значення від часу t)
    "temp": ("celsius", None, 1, lambda t: 21.0 + 3 * math.sin(t / 20) + random.uniform(-0.1, 0.1)),
    "volt": ("volt", None, 3, lambda t: 1.5 + 0.2 * math.sin(t / 5) + random.uniform(-0.005, 0.005)),
    "ohm": ("ohm", "kilo", 2, lambda t: 4.7 + random.uniform(-0.02, 0.02)),
}


def packets(mode: str, interval: float):
    unit, prefix, dec, f = MODES[mode]
    t = 0.0
    while True:
        extra = ["auto"] + (["dc"] if unit == "volt" else [])
        yield build_packet(f(t), unit, prefix, dec, extra)
        t += interval


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    out = ap.add_mutually_exclusive_group(required=True)
    out.add_argument("--port", help="COM-порт / pty, куди писати")
    out.add_argument("--file", help="записати у файл")
    out.add_argument("--stdout", action="store_true", help="писати сирі байти в stdout")
    ap.add_argument("--mode", choices=sorted(MODES), default="temp")
    ap.add_argument("--interval", type=float, default=0.5, help="секунд між вимірами")
    ap.add_argument("-n", type=int, default=0, help="скільки пакетів (0 = безкінечно)")
    a = ap.parse_args(argv)

    if a.port:
        import serial  # pyserial
        sink = serial.Serial(a.port, BAUDRATE, bytesize=8, parity="N", stopbits=1)
        delay = a.interval
    elif a.file:
        sink = open(a.file, "wb")
        delay = 0
    else:
        sink = sys.stdout.buffer
        delay = a.interval

    for i, pkt in enumerate(packets(a.mode, a.interval)):
        if a.n and i >= a.n:
            break
        sink.write(pkt)
        sink.flush()
        if delay:
            time.sleep(delay)


if __name__ == "__main__":
    main()
