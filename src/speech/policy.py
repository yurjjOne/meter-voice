"""Коли саме зачитувати значення. Прилад шле ~3 виміри на секунду, читати кожен
неможливо, тому є три режими:

  key      лише коли учень натисне клавішу (пробіл)
  change   коли показ змінився і встояв (той самий 2 виміри поспіль),
           щоб не говорити під час «стрибання» цифр
  interval кожні N секунд
"""
import time
from typing import Callable, Optional

from src.acquisition.fs9922 import Reading

MODES = ("change", "interval", "key")


class SpeechPolicy:
    def __init__(self, mode: str = "change", interval: float = 5.0, stable_count: int = 2,
                 min_gap: float = 3.0, clock: Callable[[], float] = time.monotonic) -> None:
        if mode not in MODES:
            raise ValueError(mode)
        self.mode = mode
        self.interval = interval
        self.stable_count = stable_count
        self.min_gap = min_gap
        self._clock = clock
        self._last_spoken = None  # type: Optional[str]
        self._last_time = -1e9
        self._candidate = None  # type: Optional[str]
        self._candidate_n = 0

    def should_speak(self, reading: Reading) -> bool:
        key = str(reading)
        now = self._clock()
        if self.mode == "key":
            return False
        if self.mode == "interval":
            if now - self._last_time >= self.interval:
                self._mark(key, now)
                return True
            return False
        # change
        if key == self._candidate:
            self._candidate_n += 1
        else:
            self._candidate, self._candidate_n = key, 1
        if (self._candidate_n >= self.stable_count and key != self._last_spoken
                and now - self._last_time >= self.min_gap):
            self._mark(key, now)
            return True
        return False

    def spoken_now(self, reading: Reading) -> None:
        """Викликати, коли значення зачитано за клавішею."""
        self._mark(str(reading), self._clock())

    def _mark(self, key: str, now: float) -> None:
        self._last_spoken, self._last_time = key, now
