"""Читати виміри з приладу (або емулятора) і друкувати їх.

  python -m src.acquisition.read_meter --port COM3
  python -m src.acquisition.read_meter --file demo.bin
  python -m src.acquisition.read_meter --port COM3 --raw     # сирі байти (перший тест на приладі)
"""
import argparse

from src.acquisition.fs9922 import BAUDRATE, iter_packets


def main(argv=None):
    ap = argparse.ArgumentParser()
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--port")
    src.add_argument("--file")
    ap.add_argument("--raw", action="store_true", help="показати сирі байти, нічого не розбирати")
    a = ap.parse_args(argv)

    if a.port:
        import serial
        # DTR/RTS вмикають живлення оптопари в деяких кабелях — лишаємо увімкненими
        stream = serial.Serial(a.port, BAUDRATE, bytesize=8, parity="N", stopbits=1, timeout=5)
        stream.dtr = True
        stream.rts = False
    else:
        stream = open(a.file, "rb")

    if a.raw:
        while True:
            b = stream.read(14)
            if not b:
                break
            print(b.hex(" "), repr(b))
        return

    for r in iter_packets(stream):
        print(r, "|", r.mode, "|", ",".join(r.flags))


if __name__ == "__main__":
    main()
