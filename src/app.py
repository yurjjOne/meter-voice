"""meter-voice: озвучування мультиметра Pro'sKit MT-1820.

Запуск:
  python -m src.app                      вікно, порт обирається в списку
  python -m src.app --port COM5          одразу під'єднатися до приладу
  python -m src.app --port emu           емулятор замість приладу
  python -m src.app --console --port COM5   без вікна (зручно з екранним читачем)

Клавіші у вікні:
  Пробіл  зачитати поточне значення
  R       почати / зупинити запис у таблицю
  M       режим озвучування: при зміні / кожні N секунд / лише за пробілом
  L       мова: словацька / українська / англійська
  Esc     вихід
"""
import argparse
import configparser
import os
import sys
import time

from src.acquisition.sources import list_ports, make_source
from src.core import MeterSession
from src.speech.phrases import LANGUAGES, display_text
from src.speech.policy import MODES, SpeechPolicy
from src.speech.speakers import choose_speaker

CONFIG_FILE = "meter-voice.ini"
LANG_NAMES = {"sk": "slovenčina", "uk": "українська", "en": "English"}
MODE_NAMES = {
    "change": {"sk": "pri zmene", "uk": "при зміні", "en": "on change"},
    "interval": {"sk": "pravidelne", "uk": "кожні N секунд", "en": "every N seconds"},
    "key": {"sk": "len medzerníkom", "uk": "лише за пробілом", "en": "space key only"},
}
UI = {
    "sk": {"rec_on": "Nahrávanie: {}", "rec_off": "Nahrávanie zastavené: {}", "no_data": "Čakám na údaje…",
           "lost": "Spojenie s prístrojom stratené", "connect": "Pripojiť", "mode": "Režim: {}",
           "help": "Medzerník – prečítať · R – nahrávanie · M – režim · L – jazyk · Esc – koniec"},
    "uk": {"rec_on": "Запис: {}", "rec_off": "Запис зупинено: {}", "no_data": "Чекаю на дані…",
           "lost": "Зв'язок з приладом втрачено", "connect": "Під'єднати", "mode": "Режим: {}",
           "help": "Пробіл – зачитати · R – запис · M – режим · L – мова · Esc – вихід"},
    "en": {"rec_on": "Recording: {}", "rec_off": "Recording stopped: {}", "no_data": "Waiting for data…",
           "lost": "Connection to the meter lost", "connect": "Connect", "mode": "Mode: {}",
           "help": "Space – read · R – record · M – mode · L – language · Esc – quit"},
}


def load_config(path: str) -> dict:
    cfg = configparser.ConfigParser()
    cfg.read(path, encoding="utf-8")
    s = cfg["meter-voice"] if cfg.has_section("meter-voice") else {}
    return {
        "port": s.get("port", ""),
        "lang": s.get("lang", "sk"),
        "speech_mode": s.get("speech_mode", "change"),
        "interval": float(s.get("interval", "5")),
        "speaker": s.get("speaker", "auto"),
        "format": s.get("format", "xlsx"),
        "out_dir": s.get("out_dir", "vymiry"),
        "with_mode": s.get("with_mode", "no") in ("yes", "true", "1"),
    }


def parse_args(argv=None):
    cfg = load_config(CONFIG_FILE)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", default=cfg["port"], help="COM5, emu, emu:volt або файл .bin")
    ap.add_argument("--lang", choices=LANGUAGES, default=cfg["lang"])
    ap.add_argument("--speech-mode", choices=MODES, default=cfg["speech_mode"])
    ap.add_argument("--interval", type=float, default=cfg["interval"])
    ap.add_argument("--speaker", choices=("auto", "nvda", "sapi", "espeak", "console"), default=cfg["speaker"])
    ap.add_argument("--format", choices=("csv", "xlsx"), default=cfg["format"])
    ap.add_argument("--out-dir", default=cfg["out_dir"])
    ap.add_argument("--with-mode", action="store_true", default=cfg["with_mode"], help="казати AC/DC")
    ap.add_argument("--record", action="store_true", help="почати запис одразу")
    ap.add_argument("--console", action="store_true", help="без вікна")
    return ap.parse_args(argv)


def make_session(a) -> MeterSession:
    return MeterSession(
        source=make_source(a.port),
        speaker=choose_speaker(a.lang, a.speaker),
        lang=a.lang,
        policy=SpeechPolicy(a.speech_mode, a.interval),
        out_dir=a.out_dir,
        out_format=a.format,
        with_mode=a.with_mode,
    )


# --------------------------------------------------------------------------- консоль
def run_console(a) -> int:
    if not a.port:
        ports = list_ports()
        print("Вкажіть --port. Знайдені порти:", ", ".join(ports) or "немає (спробуйте --port emu)")
        return 2
    s = make_session(a)
    s.start()
    print("Джерело: {} · голос: {} · мова: {}".format(s.source.name, s.speaker.name, a.lang))
    if a.record:
        print("Запис у", s.toggle_recording())
    try:
        while True:
            def h(r, said):
                if r is None:
                    print("Помилка:", s.error)
                    raise KeyboardInterrupt
                if said and s.speaker.name != "консоль":
                    print(said)
            s.poll(h)
            time.sleep(0.1)
    except KeyboardInterrupt:
        pass
    finally:
        path = s.recorder.path if s.recorder else None
        s.stop()
        if path:
            print("Збережено:", path)
    return 0


# --------------------------------------------------------------------------- вікно
def run_gui(a) -> int:
    import tkinter as tk
    from tkinter import ttk

    from src.table_plot.live_plot import LivePlot

    BG, FG, ACCENT = "#000000", "#FFE600", "#FFFFFF"  # висококонтрастна схема

    root = tk.Tk()
    root.title("meter-voice")
    root.configure(bg=BG)
    root.geometry("900x620")

    state = {"session": None, "lang": a.lang, "mode": a.speech_mode}

    def t(key):
        return UI[state["lang"]][key]

    top = tk.Frame(root, bg=BG)
    top.pack(fill="x", padx=10, pady=8)
    port_var = tk.StringVar(value=a.port or "")
    ports = list_ports() + ["emu", "emu:volt", "emu:ohm"]
    port_box = ttk.Combobox(top, textvariable=port_var, values=ports, width=14, font=("Segoe UI", 14))
    port_box.pack(side="left")
    connect_btn = tk.Button(top, font=("Segoe UI", 14))
    connect_btn.pack(side="left", padx=8)

    value_lbl = tk.Label(root, text="—", font=("Segoe UI", 96, "bold"), bg=BG, fg=FG)
    value_lbl.pack(pady=(10, 0))
    mode_lbl = tk.Label(root, text="", font=("Segoe UI", 28), bg=BG, fg=ACCENT)
    mode_lbl.pack()
    plot = LivePlot(root, width=860, height=200, bg=BG, fg=FG)
    plot.widget.pack(pady=6)
    status_lbl = tk.Label(root, text="", font=("Segoe UI", 16), bg=BG, fg=ACCENT, wraplength=860)
    status_lbl.pack()
    help_lbl = tk.Label(root, text="", font=("Segoe UI", 14), bg=BG, fg=ACCENT)
    help_lbl.pack(side="bottom", pady=8)

    def refresh_texts():
        connect_btn.config(text=t("connect"))
        help_lbl.config(text=t("help"))
        mode_lbl.config(text="{} · {}".format(LANG_NAMES[state["lang"]],
                                              t("mode").format(MODE_NAMES[state["mode"]][state["lang"]])))

    def connect(_=None):
        if state["session"] is not None:
            state["session"].stop()
        a.port = port_var.get().strip()
        if not a.port:
            return
        a.lang, a.speech_mode = state["lang"], state["mode"]
        s = make_session(a)
        try:
            s.start()
        except Exception as e:
            status_lbl.config(text=str(e))
            return
        state["session"] = s
        plot.clear()
        status_lbl.config(text="{} · {}".format(s.source.name, s.speaker.name))
        value_lbl.config(text=t("no_data"), font=("Segoe UI", 40))
        if a.record:
            status_lbl.config(text=t("rec_on").format(s.toggle_recording()))

    connect_btn.config(command=connect)

    def on_reading(r, said):
        s = state["session"]
        if r is None:
            status_lbl.config(text="{}: {}".format(t("lost"), s.error))
            return
        value_lbl.config(text=display_text(r, state["lang"]), font=("Segoe UI", 96, "bold"))
        plot.add(r.value)
        if said:
            # дублюємо зачитане в рядок стану: екранний читач теж його побачить
            status_lbl.config(text=said)

    def tick():
        s = state["session"]
        if s is not None:
            s.poll(on_reading)
        root.after(100, tick)

    def speak(_=None):
        s = state["session"]
        if s is not None:
            said = s.speak_now()
            if said:
                status_lbl.config(text=said)

    def record(_=None):
        s = state["session"]
        if s is None:
            return
        rec = s.recorder.path if s.recorder else None
        path = s.toggle_recording()
        text = t("rec_on").format(path) if path else t("rec_off").format(rec)
        status_lbl.config(text=text)
        s.speaker.say(text.split(":")[0])

    def cycle_mode(_=None):
        state["mode"] = MODES[(MODES.index(state["mode"]) + 1) % len(MODES)]
        s = state["session"]
        if s is not None:
            s.policy = SpeechPolicy(state["mode"], a.interval)
            s.speaker.say(MODE_NAMES[state["mode"]][state["lang"]])
        refresh_texts()

    def cycle_lang(_=None):
        state["lang"] = LANGUAGES[(LANGUAGES.index(state["lang"]) + 1) % len(LANGUAGES)]
        s = state["session"]
        if s is not None:
            s.lang = state["lang"]
            s.speaker = choose_speaker(state["lang"], a.speaker)
            s.speaker.say(LANG_NAMES[state["lang"]])
        refresh_texts()

    def quit_app(_=None):
        if state["session"] is not None:
            state["session"].stop()
        root.destroy()

    for key, fn in (("<space>", speak), ("<r>", record), ("<R>", record), ("<m>", cycle_mode), ("<M>", cycle_mode),
                    ("<l>", cycle_lang), ("<L>", cycle_lang), ("<Escape>", quit_app)):
        root.bind_all(key, fn)
    port_box.bind("<Return>", connect)
    root.protocol("WM_DELETE_WINDOW", quit_app)

    refresh_texts()
    if a.port:
        connect()
    tick()
    root.mainloop()
    return 0


def main(argv=None) -> int:
    a = parse_args(argv)
    if a.console:
        return run_console(a)
    return run_gui(a)


if __name__ == "__main__":
    sys.exit(main())
