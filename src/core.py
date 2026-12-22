"""Ядро програми: зв'язує джерело вимірів, озвучування і запис у таблицю.
Не залежить від інтерфейсу, тож працює і з вікном (app.py), і в консолі."""
import queue
import threading
from typing import Callable, List, Optional

from src.acquisition.fs9922 import Reading
from src.acquisition.sources import MeterSource
from src.speech.phrases import phrase
from src.speech.policy import SpeechPolicy
from src.speech.speakers import Speaker
from src.table_plot.recorders import Recorder, new_recorder


class MeterSession:
    def __init__(self, source: MeterSource, speaker: Speaker, lang: str = "sk",
                 policy: Optional[SpeechPolicy] = None, out_dir: str = "vymiry",
                 out_format: str = "xlsx", with_mode: bool = False) -> None:
        self.source = source
        self.speaker = speaker
        self.lang = lang
        self.policy = policy or SpeechPolicy()
        self.out_dir = out_dir
        self.out_format = out_format
        self.with_mode = with_mode
        self.last = None  # type: Optional[Reading]
        self.history = []  # type: List[Reading]
        self.recorder = None  # type: Optional[Recorder]
        self.error = None  # type: Optional[str]
        self.queue = queue.Queue()  # type: queue.Queue
        self._thread = None  # type: Optional[threading.Thread]
        self._speak_lock = threading.Lock()

    # --- потік читання -------------------------------------------------
    def start(self) -> None:
        self.source.open()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        try:
            for r in self.source.readings():
                self.queue.put(r)
        except Exception as e:  # прилад від'єднали тощо
            self.error = str(e)
            self.queue.put(None)
            return
        if not self.source.stopped:
            # потік скінчився сам: кабель витягнули або порт закрився
            self.error = "дані більше не надходять"
            self.queue.put(None)

    def stop(self) -> None:
        self.source.close()
        self.stop_recording()
        self.speaker.stop()

    # --- обробка виміру (викликати з головного потоку) ----------------
    def handle(self, r: Reading) -> Optional[str]:
        """Повертає фразу, якщо її зачитали."""
        self.last = r
        self.history.append(r)
        if len(self.history) > 600:
            del self.history[:100]
        if self.recorder is not None:
            self.recorder.add(r)
        if self.policy.should_speak(r):
            return self._say(r)
        return None

    def poll(self, handler: Callable[[Optional[Reading], Optional[str]], None]) -> None:
        """Обробити все, що накопичилось у черзі."""
        while True:
            try:
                r = self.queue.get_nowait()
            except queue.Empty:
                return
            if r is None:
                handler(None, None)
                continue
            handler(r, self.handle(r))

    # --- дії користувача -----------------------------------------------
    def speak_now(self) -> Optional[str]:
        if self.last is None:
            return None
        self.policy.spoken_now(self.last)
        return self._say(self.last)

    def _say(self, r: Reading) -> str:
        text = phrase(r, self.lang, self.with_mode)
        # озвучування може тривати секунду-дві, не блокуємо вікно
        threading.Thread(target=self._say_safe, args=(text,), daemon=True).start()
        return text

    def _say_safe(self, text: str) -> None:
        if not self._speak_lock.acquire(blocking=False):
            self.speaker.stop()
            self._speak_lock.acquire()
        try:
            self.speaker.say(text)
        except Exception:
            pass
        finally:
            self._speak_lock.release()

    def toggle_recording(self) -> Optional[str]:
        """Повертає шлях до файлу, якщо запис почався, або None, якщо зупинився."""
        if self.recorder is None:
            self.recorder = new_recorder(self.out_dir, self.out_format)
            return self.recorder.path
        self.stop_recording()
        return None

    def stop_recording(self) -> Optional[str]:
        if self.recorder is None:
            return None
        path = self.recorder.path
        self.recorder.close()
        self.recorder = None
        return path
