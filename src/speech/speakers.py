"""Способи озвучування. Спільний інтерфейс Speaker.say(text), кілька реалізацій
(поліморфізм). Програма бере першу, що працює на цьому комп'ютері:

  1. NvdaSpeaker: якщо запущено безкоштовний екранний читач NVDA, текст читає він
     своїм голосом. У NVDA вбудовано eSpeak NG зі словацькою та українською,
     тож це найкращий варіант для школи. NVDA 2023.3 ще працює на Windows 7 SP1.
  2. SapiSpeaker: голос Windows (SAPI5) через pyttsx3. На Windows 7 з коробки є
     лише англійський голос; словацький треба доставити.
  3. EspeakSpeaker: консольний eSpeak NG, якщо встановлено.
  4. ConsoleSpeaker: просто друкує текст (для екранного читача або налагодження).
"""
import ctypes
import os
import shutil
import subprocess
import sys
import threading
from abc import ABC, abstractmethod
from typing import List, Optional


class Speaker(ABC):
    name = "speaker"

    @abstractmethod
    def available(self) -> bool:
        ...

    @abstractmethod
    def say(self, text: str) -> None:
        ...

    def stop(self) -> None:
        pass


class ConsoleSpeaker(Speaker):
    name = "консоль"

    def __init__(self, stream=None) -> None:
        self.stream = stream or sys.stdout
        self.history = []  # type: List[str]

    def available(self) -> bool:
        return True

    def say(self, text: str) -> None:
        self.history.append(text)
        print(text, file=self.stream, flush=True)


class NvdaSpeaker(Speaker):
    """Через nvdaControllerClient.dll (кладеться поруч з програмою, папка lib/)."""

    name = "NVDA"
    _DLL_NAMES = ("nvdaControllerClient.dll", "nvdaControllerClient32.dll", "nvdaControllerClient64.dll")

    def __init__(self, lib_dir: Optional[str] = None) -> None:
        self._dll = None
        if os.name != "nt":
            return
        dirs = [lib_dir] if lib_dir else []
        dirs.append(os.path.join(_app_dir(), "lib"))
        for d in dirs:
            for n in self._DLL_NAMES:
                p = os.path.join(d, n)
                if os.path.exists(p):
                    try:
                        self._dll = ctypes.windll.LoadLibrary(p)
                        return
                    except OSError:
                        pass

    def available(self) -> bool:
        return self._dll is not None and self._dll.nvdaController_testIfRunning() == 0

    def say(self, text: str) -> None:
        self._dll.nvdaController_cancelSpeech()
        self._dll.nvdaController_speakText(ctypes.c_wchar_p(text))

    def stop(self) -> None:
        if self._dll is not None:
            self._dll.nvdaController_cancelSpeech()


# Як шукати голос потрібної мови серед голосів SAPI
_VOICE_HINTS = {
    "sk": ("sk-sk", "slovak", "sloven", "041b"),
    "uk": ("uk-ua", "ukrain", "0422"),
    "en": ("en-us", "en-gb", "english", "0409", "0809"),
}


class SapiSpeaker(Speaker):
    name = "голос Windows"

    def __init__(self, lang: str = "sk", rate: int = 150, strict_lang: bool = True) -> None:
        self.lang = lang
        self.rate = rate
        self.strict_lang = strict_lang
        self._engine = None
        self._lock = threading.Lock()
        self.voice_name = None
        try:
            import pyttsx3
        except ImportError:
            return
        try:
            engine = pyttsx3.init()
        except Exception:
            return
        voice = _find_voice(engine.getProperty("voices"), lang)
        if voice is None and strict_lang:
            return
        if voice is not None:
            engine.setProperty("voice", voice.id)
            self.voice_name = voice.name
        engine.setProperty("rate", rate)
        self._engine = engine

    def available(self) -> bool:
        return self._engine is not None

    def say(self, text: str) -> None:
        with self._lock:
            self._engine.stop()
            self._engine.say(text)
            self._engine.runAndWait()


def _find_voice(voices, lang: str):
    hints = _VOICE_HINTS.get(lang, ())
    for v in voices:
        blob = " ".join([str(v.id), str(v.name)] + [str(x) for x in (v.languages or [])]).lower()
        if any(h in blob for h in hints):
            return v
    return None


class EspeakSpeaker(Speaker):
    name = "eSpeak NG"

    def __init__(self, lang: str = "sk", rate: int = 150) -> None:
        self.lang = lang
        self.rate = rate
        self.exe = shutil.which("espeak-ng") or shutil.which("espeak")
        if not self.exe and os.name == "nt":
            p = r"C:\Program Files\eSpeak NG\espeak-ng.exe"
            self.exe = p if os.path.exists(p) else None
        self._proc = None

    def available(self) -> bool:
        return bool(self.exe)

    def say(self, text: str) -> None:
        self.stop()
        self._proc = subprocess.Popen([self.exe, "-v", self.lang, "-s", str(self.rate), text])

    def stop(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            self._proc.terminate()


def _app_dir() -> str:
    if getattr(sys, "frozen", False):  # зібрано в .exe
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def choose_speaker(lang: str, prefer: str = "auto") -> Speaker:
    """prefer: auto | nvda | sapi | espeak | console."""
    candidates = {
        "nvda": lambda: NvdaSpeaker(),
        "sapi": lambda: SapiSpeaker(lang),
        "espeak": lambda: EspeakSpeaker(lang),
        "console": lambda: ConsoleSpeaker(),
    }
    order = ["nvda", "sapi", "espeak", "console"] if prefer == "auto" else [prefer, "console"]
    for key in order:
        try:
            s = candidates[key]()
        except Exception:
            continue
        if s.available():
            return s
    return ConsoleSpeaker()
