"""Перетворення виміру на фразу для озвучування: «двадцять один і три десятих градуса»
голосовий рушій прочитає сам, ми лише даємо правильний текст: число з комою,
знак, множник і одиницю в правильній граматичній формі.

Мови: sk (словацька), uk (українська), en (англійська).
"""
from typing import Optional

from src.acquisition.fs9922 import Reading

# Форми одиниць: (1, 2-4, 5+, дробове число)
_UNITS = {
    "sk": {
        "В": ("volt", "volty", "voltov", "voltu"),
        "А": ("ampér", "ampéry", "ampérov", "ampéra"),
        "Ом": ("ohm", "ohmy", "ohmov", "ohmu"),
        "Гц": ("hertz", "hertzy", "hertzov", "hertza"),
        "Ф": ("farad", "farady", "faradov", "faradu"),
        "°C": ("stupeň Celzia", "stupne Celzia", "stupňov Celzia", "stupňa Celzia"),
        "°F": ("stupeň Fahrenheita", "stupne Fahrenheita", "stupňov Fahrenheita", "stupňa Fahrenheita"),
        "%": ("percento", "percentá", "percent", "percenta"),
        "hFE": ("hFE",) * 4,
    },
    "uk": {
        "В": ("вольт", "вольти", "вольт", "вольта"),
        "А": ("ампер", "ампери", "ампер", "ампера"),
        "Ом": ("ом", "оми", "ом", "ома"),
        "Гц": ("герц", "герци", "герц", "герца"),
        "Ф": ("фарад", "фаради", "фарад", "фаради"),
        "°C": ("градус Цельсія", "градуси Цельсія", "градусів Цельсія", "градуса Цельсія"),
        "°F": ("градус Фаренгейта", "градуси Фаренгейта", "градусів Фаренгейта", "градуса Фаренгейта"),
        "%": ("відсоток", "відсотки", "відсотків", "відсотка"),
        "hFE": ("hFE",) * 4,
    },
    "en": {
        "В": ("volt", "volts", "volts", "volts"),
        "А": ("ampere", "amperes", "amperes", "amperes"),
        "Ом": ("ohm", "ohms", "ohms", "ohms"),
        "Гц": ("hertz",) * 4,
        "Ф": ("farad", "farads", "farads", "farads"),
        "°C": ("degree Celsius", "degrees Celsius", "degrees Celsius", "degrees Celsius"),
        "°F": ("degree Fahrenheit", "degrees Fahrenheit", "degrees Fahrenheit", "degrees Fahrenheit"),
        "%": ("percent",) * 4,
        "hFE": ("hFE",) * 4,
    },
}

_PREFIXES = {
    "sk": {"н": "nano", "мк": "mikro", "м": "mili", "к": "kilo", "М": "mega"},
    "uk": {"н": "нано", "мк": "мікро", "м": "мілі", "к": "кіло", "М": "мега"},
    "en": {"н": "nano", "мк": "micro", "м": "milli", "к": "kilo", "М": "mega"},
}

_WORDS = {
    "sk": {"minus": "mínus", "ol": "preťaženie", "ac": "striedavé", "dc": "jednosmerné", "decimal": ","},
    "uk": {"minus": "мінус", "ol": "перевантаження", "ac": "змінна", "dc": "постійна", "decimal": ","},
    "en": {"minus": "minus", "ol": "overload", "ac": "AC", "dc": "DC", "decimal": "."},
}

LANGUAGES = ("sk", "uk", "en")


def _plural_index(number_text: str) -> int:
    """Індекс форми одиниці за записом числа (без знака)."""
    if "," in number_text or "." in number_text:
        return 3
    n = int(number_text)
    last2, last = n % 100, n % 10
    if 11 <= last2 <= 14:
        return 2
    if last == 1:
        return 0
    if 2 <= last <= 4:
        return 1
    return 2


def _plural_index_sk(number_text: str) -> int:
    # У словацькій: 1 volt, 2-4 volty, 5+ (і 0) voltov, без правила останньої цифри
    if "," in number_text or "." in number_text:
        return 3
    n = int(number_text)
    if n == 1:
        return 0
    if 2 <= n <= 4:
        return 1
    return 2


def format_number(value: float, lang: str) -> str:
    s = "{:.3f}".format(abs(value)).rstrip("0").rstrip(".")
    return s.replace(".", _WORDS[lang]["decimal"])


def phrase(reading: Reading, lang: str = "sk", with_mode: bool = False) -> str:
    if lang not in LANGUAGES:
        raise ValueError("мова {} не підтримується".format(lang))
    w = _WORDS[lang]
    if reading.overload:
        return w["ol"]
    num = format_number(reading.value, lang)
    parts = []
    if reading.value < 0 and num not in ("0",):
        parts.append(w["minus"])
    parts.append(num)
    if reading.unit:
        idx = _plural_index_sk(num) if lang == "sk" else _plural_index(num)
        forms = _UNITS[lang].get(reading.unit)
        unit_word = forms[idx] if forms else reading.unit
        prefix = _PREFIXES[lang].get(reading.prefix, "") if reading.prefix else ""
        parts.append(prefix + unit_word)
    if with_mode and reading.mode:
        parts.append(w[reading.mode.lower()])
    return " ".join(parts)


# Як показувати на екрані: латинські позначення для sk/en, українські для uk
_LATIN_UNITS = {"В": "V", "А": "A", "Ом": "Ω", "Гц": "Hz", "Ф": "F"}
_LATIN_PREFIX = {"н": "n", "мк": "µ", "м": "m", "к": "k", "М": "M"}


def display_text(reading: Reading, lang: str = "sk") -> str:
    """Текст для великого табло: '21,6 °C', '-1,234 V', 'OL'."""
    if reading.overload:
        return "OL"
    num = format_number(reading.value, lang)
    if reading.value < 0 and num != "0":
        num = "-" + num
    unit, prefix = reading.unit, reading.prefix
    if lang != "uk":
        unit = _LATIN_UNITS.get(unit, unit)
        prefix = _LATIN_PREFIX.get(prefix, prefix)
    return "{} {}{}".format(num, prefix, unit).strip()
