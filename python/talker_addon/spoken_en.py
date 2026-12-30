# SPDX-License-Identifier: Apache-2.0
"""Angielska wersja tekstu do czytania na głos. Jak w polskiej: na końcu nie zostaje żadna cyfra.

Daty liczbowe czytane są w kolejności dzień, miesiąc, rok (chyba że druga liczba nie może być miesiącem).
``oficjalnie``: „nine thirty”, „seventeen hundred”. ``potocznie``: „half past nine”, „five p m”.
"""

from __future__ import annotations

import re

from talker_addon.numbers_en import LIMIT, cardinal, digits, ordinal, year

MONTHS = ("January February March April May June July August September October November December").split()
_MONTH = "|".join(MONTHS)

#: skrót: (jeden, wiele)
UNITS = {
    "km/h": ("kilometre per hour", "kilometres per hour"),
    "km": ("kilometre", "kilometres"),
    "cm": ("centimetre", "centimetres"),
    "mm": ("millimetre", "millimetres"),
    "m2": ("square metre", "square metres"),
    "kg": ("kilogram", "kilograms"),
    "g": ("gram", "grams"),
    "ml": ("millilitre", "millilitres"),
    "l": ("litre", "litres"),
    "min": ("minute", "minutes"),
    "sec": ("second", "seconds"),
    "h": ("hour", "hours"),
    "%": ("percent", "percent"),
    "°C": ("degree Celsius", "degrees Celsius"),
    "°F": ("degree Fahrenheit", "degrees Fahrenheit"),
    "m": ("metre", "metres"),
}
#: waluta: (jeden, wiele, setna, setne)
CURRENCIES = {
    "£": ("pound", "pounds", "penny", "pence"),
    "gbp": ("pound", "pounds", "penny", "pence"),
    "$": ("dollar", "dollars", "cent", "cents"),
    "usd": ("dollar", "dollars", "cent", "cents"),
    "€": ("euro", "euros", "cent", "cents"),
    "eur": ("euro", "euros", "cent", "cents"),
    "zł": ("zloty", "zlotys", "grosz", "groszy"),
    "zl": ("zloty", "zlotys", "grosz", "groszy"),
    "pln": ("zloty", "zlotys", "grosz", "groszy"),
}
_SCALE = {"k": 1000, "thousand": 1000, "m": 10**6, "mln": 10**6, "million": 10**6, "bn": 10**9, "billion": 10**9}

_ABBREVIATIONS = (
    (r"(?i)\bmon\.?\s?-\s?fri\b\.?", "Monday to Friday"),
    (r"(?i)\bmon\.?\s?-\s?sat\b\.?", "Monday to Saturday"),
    (r"\be\.g\.", "for example"),
    (r"\bi\.e\.", "that is"),
    (r"(?i)\bapprox\.", "approximately"),
    (r"(?<![\d.,])(\d{1,2})p\b", r"\1 pence"),
    (r"\b[Nn]o\.(?=\s*\d)", "number"),
    (r"\b[Tt]el\.(?=\s*:?\s*[+\d])", "phone"),
    (r"(?i)(?<=\d)\s?a\.m\.", " a m"),
    (r"(?i)(?<=\d)\s?p\.m\.", " p m"),
    (r"(?i)(?<=\d)\s?am\b", " a m"),
    (r"(?i)(?<=\d)\s?pm\b", " p m"),
)

_NUMBER = r"(?:\d{1,3}(?:[ ,]\d{3})+(?!\d)|\d+)"


def _value(number: str) -> int:
    return int(re.sub(r"\D", "", number))


def _whole(number: str) -> str:
    value = _value(number)
    return cardinal(value) if value < LIMIT else digits(number)


def _decimal(whole: str, fraction: str) -> str:
    text = _whole(whole)
    return f"{text} point {digits(fraction)}" if fraction else text


# ------------------------------------------------------------ daty


def _date(day: int, month: int, year_number: str | None) -> str:
    words = f"the {ordinal(day)} of {MONTHS[month - 1]}"
    return words + (f" {year(int(year_number))}" if year_number else "")


def _numeric(m: re.Match[str]) -> str:
    first, second = int(m["a"]), int(m["b"])
    day, month = (second, first) if second > 12 >= first else (first, second)
    if not (1 <= day <= 31 and 1 <= month <= 12):
        return m.group(0)
    return _date(day, month, m["y"])


def _dates(text: str) -> str:
    text = re.sub(
        r"(?<![\d.])(?P<y>(?:19|20)\d\d)-(?P<m>\d\d)-(?P<d>\d\d)(?!\d)",
        lambda m: (
            _date(int(m["d"]), int(m["m"]), m["y"]) if 1 <= int(m["m"]) <= 12 and 1 <= int(m["d"]) <= 31 else m.group(0)
        ),
        text,
    )
    text = re.sub(r"(?<![\d.])(?P<a>\d{1,2})([./-])(?P<b>\d{1,2})\2(?P<y>(?:19|20)\d\d)(?!\d)", _numeric, text)

    def day_first(m: re.Match[str]) -> str:
        day = int(m["d"])
        if not 1 <= day <= 31:
            return m.group(0)
        words = f"{ordinal(day)} of {m['m']}" + (f" {year(int(m['y']))}" if m["y"] else "")
        before = m.string[: m.start()].rstrip().lower()
        return words if before.endswith("the") else f"the {words}"

    text = re.sub(
        rf"(?<![\d.,])(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?(?P<m>{_MONTH})\b"
        rf"(?:,?\s+(?P<y>(?:19|20)\d\d)(?!\d))?",
        day_first,
        text,
    )

    def month_first(m: re.Match[str]) -> str:
        day = int(m["d"])
        if not 1 <= day <= 31:
            return m.group(0)
        return f"{m['m']} the {ordinal(day)}" + (f", {year(int(m['y']))}" if m["y"] else "")

    text = re.sub(
        rf"\b(?P<m>{_MONTH})\s+(?P<d>\d{{1,2}})(?:st|nd|rd|th)?(?![\d:])(?:,?\s+(?P<y>(?:19|20)\d\d)(?!\d))?",
        month_first,
        text,
    )
    return re.sub(
        rf"\b(?P<w>(?i:in|since|year|{_MONTH}|of {_MONTH}))\s+(?P<y>(?:19|20)\d\d)(?![.,]?\d)",
        lambda m: f"{m['w']} {year(int(m['y']))}",
        text,
    )


# ------------------------------------------------------------ godziny


def _clock(hour: int, minute: int, style: str, suffix: bool) -> str:
    hour %= 24
    if style == "potocznie" and minute % 5 == 0:
        now = hour % 12 or 12
        following = (hour + 1) % 12 or 12
        if not minute:
            if hour == 0:
                return "midnight"
            if hour == 12:
                return "noon"
            if suffix:
                return cardinal(now)
            return f"{cardinal(now)} p m" if hour > 12 else f"{cardinal(now)} o'clock"
        if minute == 30:
            return f"half past {cardinal(now)}"
        part = "quarter" if minute in (15, 45) else cardinal(minute if minute < 30 else 60 - minute)
        return f"{part} past {cardinal(now)}" if minute < 30 else f"{part} to {cardinal(following)}"
    if not minute:
        if suffix:
            return cardinal(hour)
        if hour == 0:
            return "midnight"
        return f"{cardinal(hour)} o'clock" if hour <= 12 else f"{cardinal(hour)} hundred"
    spoken_hour = cardinal(hour) if hour else "zero"
    return f"{spoken_hour} {'oh ' if minute < 10 else ''}{cardinal(minute)}"


def _times(text: str, style: str) -> str:
    time = r"(?:[01]?\d|2[0-4]):[0-5]\d"

    def one(m: re.Match[str]) -> str:
        hour, minute = (int(x) for x in m["t"].split(":"))
        suffix = bool(re.match(r"\s?[ap] m\b", m.string[m.end() :]))
        return _clock(hour, minute, style, suffix)

    text = re.sub(rf"(?<![\d:])(?P<a>{time})\s?-\s?(?=(?:{time})(?![\d:]))", r"\g<a> to ", text)
    text = re.sub(rf"(?<![\d:])(?P<t>{time})(?![\d:])", one, text)
    return re.sub(
        r"(?i)\b(?P<w>open|hours|from)(?P<gap>:?\s+)(?P<a>[01]?\d|2[0-4])\s?-\s?(?P<b>[01]?\d|2[0-4])(?![\d:.,])",
        lambda m: f"{m['w']}{m['gap']}{cardinal(int(m['a']))} to {cardinal(int(m['b']))}",
        text,
    )


# ------------------------------------------------------------ kwoty i jednostki

_VALUE = rf"(?P<whole>{_NUMBER})(?:\.(?P<fraction>\d{{1,2}})(?!\d)|,(?P<comma>\d{{2}})(?!\d))?"
_SIGN = r"(?:(?<![\w.,-])(?P<sign>-))?(?<![\d.,])"


def _money_words(m: re.Match[str], currency: str) -> str:
    one, many, cent, cents = CURRENCIES[currency.lower()]
    fraction = m["fraction"] or m["comma"] or ""
    scale = _SCALE.get((m["scale"] or "").lower(), 1)
    value = _value(m["whole"]) * scale
    minus = "minus " if m["sign"] else ""
    if scale > 1 and fraction:
        value += int(fraction.ljust(2, "0")) * scale // 100
        fraction = ""
    words = f"{cardinal(value)} {one if value == 1 else many}"
    part = int(fraction.ljust(2, "0")) if fraction else 0
    if part:
        small = f"{cardinal(part)} {cent if part == 1 else cents}"
        words = small if not value else f"{words} {small}"
    return minus + words


def _money(text: str) -> str:
    scale = r"(?:\s?(?P<scale>(?i:k|thousand|million|billion|bn|mln|m))\b)?"
    text = re.sub(rf"{_SIGN}(?P<cur>[£$€])\s?{_VALUE}{scale}", lambda m: _money_words(m, m["cur"]), text)
    return re.sub(
        rf"{_SIGN}{_VALUE}{scale}\s?(?P<cur>[£$€]|(?i:zł|zl|pln|eur|usd|gbp)(?![^\W\d_]))",
        lambda m: _money_words(m, m["cur"]),
        text,
    )


def _units(text: str) -> str:
    keys = "|".join(re.escape(k) for k in sorted(UNITS, key=len, reverse=True))

    def one(m: re.Match[str]) -> str:
        fraction = m["fraction"] or m["comma"] or ""
        single = _value(m["whole"]) == 1 and not fraction.strip("0")
        name = UNITS[m["unit"]][0 if single else 1]
        return f"{'minus ' if m['sign'] else ''}{_decimal(m['whole'], fraction.rstrip('0'))} {name}"

    return re.sub(rf"{_SIGN}{_VALUE}\s?(?P<unit>{keys})(?![^\W_])", one, text)


# ------------------------------------------------------------ numery i reszta


def _grouped(number: str) -> str:
    plus = "plus " if number.startswith("+") else ""
    groups = re.findall(r"\d+", number)
    return plus + ", ".join(digits(g) for g in groups)


def _identifiers(text: str) -> str:
    text = re.sub(
        r"(?i)\b(?P<w>(?:phone|number|code|pin|order|invoice|account|id)(?:\s+(?:number|is))*)(?P<gap>\s*[:#]?\s*)"
        r"(?P<v>\+?\d[\d -]*\d|\d)(?![\d:]|[.,]\d)",
        lambda m: f"{m['w']}{m['gap'] or ' '}{_grouped(m['v'])}",
        text,
    )
    # telefon bez etykiety, długie ciągi i zera wiodące czytane są cyframi
    text = re.sub(r"(?<![\w.,])\+\d[\d -]{5,}\d(?![\d])", lambda m: _grouped(m.group(0)), text)
    text = re.sub(r"(?<![\w.,])\d{3}([ -])\d{3}\1\d{3}(?![\d]|[.,]\d)", lambda m: _grouped(m.group(0)), text)
    return re.sub(r"(?<![\d.,])(?:0\d+|\d{9,})(?![\d]|[.,]\d)", lambda m: digits(m.group(0)), text)


def _plain(text: str) -> str:
    text = re.sub(r"(?<![\d.,])(\d{1,3})(?:st|nd|rd|th)\b", lambda m: ordinal(int(m.group(1))), text)
    text = re.sub(r"(?<=\d)\s?-\s?(?=\d)", " to ", text)
    text = re.sub(r"(?<![\w.,-])-(?=\d)", "minus ", text)
    text = re.sub(
        rf"(?<![\d.])(?P<whole>{_NUMBER})\.(?P<fraction>\d+)(?![\d]|\.\d)",
        lambda m: _decimal(m["whole"], m["fraction"]),
        text,
    )
    text = re.sub(
        r"(?<![\d.])\d+(?:\.\d+){2,}", lambda m: " point ".join(digits(p) for p in m.group(0).split(".")), text
    )
    # cyfra przyklejona do litery („A4”) dostaje odstęp
    text = re.sub(r"(?<=[^\W\d_])(?=\d)", " ", text)
    return re.sub(_NUMBER, lambda m: _whole(m.group(0)), text)


def spoken_en(text: str, hour_style: str) -> str:
    for pattern, words in _ABBREVIATIONS:
        text = re.sub(pattern, words, text)
    text = text.replace("#", " number ")
    for step in (_dates, lambda t: _times(t, hour_style), _money, _units, _identifiers, _plain):
        text = step(text)
    # to, czego nie złapały reguły (np. cyfry w kodzie „A4”)
    text = re.sub(r"\d+", lambda m: f" {digits(m.group(0))} ", text)
    return text
