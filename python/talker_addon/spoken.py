# SPDX-License-Identifier: Apache-2.0
"""Tekst do czytania na głos: liczby, daty, godziny, kwoty i numery zapisane słownie z polską odmianą.

Pola i napisy zostają z cyframi, przez ``spoken`` przechodzi tylko to, co trafia do syntezy. Na końcu nie ma prawa
zostać żadna cyfra: to, czego reguły nie rozpoznały, czytane jest jako liczba albo cyfra po cyfrze.

Reguły działają po kolei, od najbardziej szczegółowych (data, godzina, kwota) do zwykłej liczby. Przypadek liczebnika
wynika ze słowa przed liczbą (przyimek) i z końcówki słowa po niej.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass

from talker_addon.numbers_pl import LIMIT, cardinal, digits, ordinal, plural_kind
from talker_addon.spoken_en import spoken_en

#: ``oficjalnie``: „dziewiąta trzydzieści”. ``potocznie``: „wpół do dziesiątej”.
HOUR_STYLES = ("oficjalnie", "potocznie")

MONTHS = (
    "stycznia",
    "lutego",
    "marca",
    "kwietnia",
    "maja",
    "czerwca",
    "lipca",
    "sierpnia",
    "września",
    "października",
    "listopada",
    "grudnia",
)
_MONTH = "|".join(MONTHS)


@dataclass(frozen=True)
class Unit:
    gender: str
    one: str  # 1 złoty
    acc: str  # za 1 minutę
    gen: str  # do 1 minuty, także po ułamku: 2,5 minuty
    ins: str  # przed 1 minutą
    loc: str  # po 1 minucie
    few: str  # 2 minuty
    many: str  # 5 minut
    ins_pl: str
    loc_pl: str

    def form(self, n: int, case: str) -> str:
        if n == 1:
            return {"nom": self.one, "acc": self.acc, "gen": self.gen, "ins": self.ins, "loc": self.loc}[case]
        if case == "gen":
            return self.many
        if case == "loc":
            return self.loc_pl
        if case == "ins":
            return self.ins_pl
        return self.few if plural_kind(n) == "few" else self.many


def _u(gender: str, forms: str) -> Unit:
    return Unit(gender, *forms.split("|"))


def _fixed(gender: str, word: str) -> Unit:
    return Unit(gender, *([word] * 9))


ZLOTY = _u("m", "złoty|złoty|złotego|złotym|złotym|złote|złotych|złotymi|złotych")
GROSZ = _u("m", "grosz|grosz|grosza|groszem|groszu|grosze|groszy|groszami|groszach")
EURO = _fixed("n", "euro")
DOLLAR = _u("m", "dolar|dolara|dolara|dolarem|dolarze|dolary|dolarów|dolarami|dolarach")
POUND = _u("m", "funt|funt|funta|funtem|funcie|funty|funtów|funtami|funtach")
HOUR = _u("f", "godzina|godzinę|godziny|godziną|godzinie|godziny|godzin|godzinami|godzinach")
MINUTE = _u("f", "minuta|minutę|minuty|minutą|minucie|minuty|minut|minutami|minutach")
SECOND = _u("f", "sekunda|sekundę|sekundy|sekundą|sekundzie|sekundy|sekund|sekundami|sekundach")


def _masculine(stem: str, locative: str) -> Unit:
    """Metr, gram, litr i ich wielokrotności."""
    return Unit(
        "m",
        stem,
        stem,
        stem + "a",
        stem + "em",
        locative,
        stem + "y",
        stem + "ów",
        stem + "ami",
        stem + "ach",
    )


UNITS: dict[str, Unit] = {
    "km": _masculine("kilometr", "kilometrze"),
    "m": _masculine("metr", "metrze"),
    "cm": _masculine("centymetr", "centymetrze"),
    "mm": _masculine("milimetr", "milimetrze"),
    "kg": _masculine("kilogram", "kilogramie"),
    "dag": _masculine("dekagram", "dekagramie"),
    "g": _masculine("gram", "gramie"),
    "l": _masculine("litr", "litrze"),
    "ml": _masculine("mililitr", "mililitrze"),
    "h": HOUR,
    "godz": HOUR,
    "min": MINUTE,
    "sek": SECOND,
    "s": SECOND,
    "gr": GROSZ,
    "%": _fixed("m", "procent"),
    "°C": _u(
        "m",
        "stopień Celsjusza|stopień Celsjusza|stopnia Celsjusza|stopniem Celsjusza|stopniu Celsjusza|"
        "stopnie Celsjusza|stopni Celsjusza|stopniami Celsjusza|stopniach Celsjusza",
    ),
    "m2": _u(
        "m",
        "metr kwadratowy|metr kwadratowy|metra kwadratowego|metrem kwadratowym|metrze kwadratowym|"
        "metry kwadratowe|metrów kwadratowych|metrami kwadratowymi|metrach kwadratowych",
    ),
    "km/h": _u(
        "m",
        "kilometr na godzinę|kilometr na godzinę|kilometra na godzinę|kilometrem na godzinę|"
        "kilometrze na godzinę|kilometry na godzinę|kilometrów na godzinę|kilometrami na godzinę|"
        "kilometrach na godzinę",
    ),
}
CURRENCIES: dict[str, Unit] = {
    "zł": ZLOTY,
    "zl": ZLOTY,
    "pln": ZLOTY,
    "złoty": ZLOTY,
    "złote": ZLOTY,
    "złotych": ZLOTY,
    "eur": EURO,
    "euro": EURO,
    "€": EURO,
    "usd": DOLLAR,
    "$": DOLLAR,
    "dolar": DOLLAR,
    "dolary": DOLLAR,
    "dolarów": DOLLAR,
    "gbp": POUND,
    "£": POUND,
}

# ---------------------------------------------------------------- kontekst

_GEN_BEFORE = frozenset("od do około ok powyżej poniżej bez spośród oprócz dla koło u ciągu granicach niż".split())
#: po tych słowach liczba z przyimkiem „od ... do” brzmiałaby źle
_ACC_BEFORE = frozenset("za na w we przez co o po".split())
_WORD = r"[^\W\d_]+"


def _previous(text: str, end: int, count: int = 3) -> list[str]:
    """Ostatnie słowa przed pozycją (małymi literami, najbliższe na końcu). Kropka kończy zdanie."""
    chunk = text[max(0, end - 60) : end].lower()
    # skróty z kropką nie kończą zdania
    chunk = re.sub(r"\b(godz|ok|r|nr|tel|ul|dn)\.", r"\1", chunk)
    chunk = re.split(r"[.!?;\n]", chunk)[-1]
    return re.findall(_WORD, chunk)[-count:]


def _before(text: str, end: int) -> str:
    words = _previous(text, end, 1)
    return words[0] if words else ""


def _next(text: str, start: int) -> str:
    found = re.match(rf"[ \t]*({_WORD})", text[start:])
    return found.group(1) if found else ""


def _gender(noun: str) -> str:
    """Rodzaj słowa po liczbie, po końcówce. Wystarcza do „jeden/jedna/jedno” i „dwa/dwie/dwóch”."""
    low = noun.lower()
    if low in _PERSONAL:
        return "mp"
    if low in _FEMININE or low.endswith(("cje", "cji", "cja", "ość", "ości", "sja", "zja")):
        return "f"
    if low.endswith(("a", "ę")) and low not in _MASCULINE_A:
        return "f"
    if low.endswith(("o", "um")) or low in ("okno", "zdanie", "spotkanie", "zamówienie", "miejsce", "zgłoszenie"):
        return "n"
    return "m"


_FEMININE = frozenset(
    "godziny minuty sekundy osoby doby sztuki kawy noce noc strony wizyty rzeczy opcje sprawy złotówki kartki "
    "paczki faktury usługi książki rozmowy minut godzin sekund osób nocy sztuk wizyt stron paczek faktur usług "
    "osobami godzinami minutami osobach godzinach minutach sekundach dobie dobę rata raty rat sala sale".split()
)
_MASCULINE_A = frozenset("dnia miesiąca roku tygodnia metra kilometra kilograma litra".split())
_PERSONAL = frozenset(
    "klientów pracowników gości uczestników pasażerów mężczyzn pacjentów uczniów studentów kierowców klienci "
    "pracownicy uczestnicy pasażerowie pacjenci".split()
)


def _agreeing(noun: str, n: int, case: str) -> str:
    """Po 2-4 słowo na „a” to nie żeński: „dwa miejsca”, „dwa okna” (żeńskie mają „dwie osoby”)."""
    gender = _gender(noun)
    if gender == "f" and plural_kind(n) == "few" and case in ("nom", "acc") and noun.lower().endswith("a"):
        return "n"
    return gender


def _case_for(previous: str, noun: str) -> str:
    low = noun.lower()
    if low.endswith("ami") or (previous == "przed" and low.endswith(("mi", "ą"))):
        return "ins"
    if low.endswith(("ach", "ech")):
        return "gen"
    if previous in _GEN_BEFORE:
        return "gen"
    if previous in ("za", "na", "w", "we", "przez", "co") or low.endswith("ę"):
        return "acc"
    return "nom"


def _unit_case(previous: str) -> str:
    """Przypadek, gdy jednostka jest skrótem (odmieniamy liczbę i jej nazwę)."""
    if previous in _GEN_BEFORE:
        return "gen"
    if previous in ("po", "przy"):
        return "loc"
    if previous in ("przed", "między", "pomiędzy"):
        return "ins"
    if previous in ("za", "na", "w", "we", "przez", "co"):
        return "acc"
    return "nom"


def _amount(whole: int, fraction: str, unit: Unit, case: str) -> str:
    if not fraction or not int(fraction):
        return f"{cardinal(whole, case, unit.gender)} {unit.form(whole, case)}"
    if unit in (ZLOTY, EURO, DOLLAR, POUND):
        cents = int(fraction.ljust(2, "0"))
        small = GROSZ if unit is ZLOTY else _masculine("cent", "cencie")
        second = f"{cardinal(cents, case, 'm')} {small.form(cents, case)}"
        return second if not whole else f"{_amount(whole, '', unit, case)} {second}"
    return f"{_decimal(whole, fraction, unit.gender, True)} {unit.gen}"


def _decimal(whole: int, fraction: str, gender: str, with_unit: bool) -> str:
    if with_unit and fraction.rstrip("0") == "5":
        if whole == 0:
            return "pół"
        if whole == 1:
            return "półtorej" if gender == "f" else "półtora"
        return f"{cardinal(whole, 'nom', gender)} i pół"
    zeros = len(fraction) - len(fraction.lstrip("0"))
    rest = fraction.lstrip("0")
    words = ["zero"] * zeros
    if rest:
        words.append(cardinal(int(rest)) if len(rest) <= 3 else digits(rest))
    return f"{cardinal(whole)} przecinek {' '.join(words)}"


# ---------------------------------------------------------------- przygotowanie

_ABBREVIATIONS = (
    (r"(?i)\bpon\.\s?-\s?pt\.", "od poniedziałku do piątku"),
    (r"(?i)\bpon\.\s?-\s?sob\.", "od poniedziałku do soboty"),
    (r"\bm\.\s?in\.", "między innymi"),
    (r"\bnp\.", "na przykład"),
    (r"\btj\.", "to jest"),
    (r"\bitd\.", "i tak dalej"),
    (r"\bitp\.", "i tym podobne"),
    (r"\bok\.(?=\s*\d)", "około"),
    (r"\b[Nn]r\b\.?(?=\s*:?\s*\d)", "numer"),
    (r"\b[Tt]el\.(?=\s*:?\s*[+\d])", "telefon"),
    (r"\b[Uu]l\.", "ulica"),
    (r"\bdn\.(?=\s*\d)", "dnia"),
)


def _strip_markup(text: str, half_after_digit: str, half: str) -> str:
    """Bez znaczników Markdown i znaków, których synteza nie przeczyta (wspólne dla obu języków)."""
    text = re.sub(r"(?<=\d)\s?½", half_after_digit, text).replace("½", half)
    text = text.replace("m²", "m2")
    text = unicodedata.normalize("NFKC", text).replace("\u00a0", " ").replace("\u202f", " ")
    # pole z formatowaniem poprzedza znaki ukośnikiem: „1\.”, „\-”
    text = re.sub(r"\\([\\`*_{}\[\]()#+\-.!>~|])", r"\1", text)
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"(?m)^[ \t]{0,3}(#{1,6}|>|[-*+])\s+", "", text)
    text = re.sub(r"\*\*|__|`|~~|(?<!\w)[*_](?=\w)|(?<=\w)[*_](?!\w)", "", text)
    return text.replace("–", "-").replace("—", "-").replace("−", "-")


def _clean(text: str) -> str:
    text = _strip_markup(text, ",5", "pół")
    for pattern, words in _ABBREVIATIONS:
        text = re.sub(pattern, words, text)
    # jednostka przyklejona do liczby: 5km, 100zł, 30min
    text = re.sub(
        r"(\d)(zł|zl|PLN|EUR|USD|km/h|km|cm|mm|kg|dag|min|sek|godz|ml|m2|h|m|g|l)(?![^\W_])",
        r"\1 \2",
        text,
    )
    return text


# ---------------------------------------------------------------- daty i lata


def _year(year: int, case: str) -> str:
    return ordinal(year, case, "m")


def _date_case(previous: str) -> str:
    if previous in ("jest", "to", "data", "dziś", "dzisiaj", "jutro", "wypada"):
        return "nom"
    if previous in ("przed", "między", "pomiędzy", "po"):
        return "ins"
    return "gen"


def _date(m: re.Match[str], day: int, month: int, year: int | None) -> str:
    text = m.string
    previous = _before(text, m.start())
    # „Termin: 30.12” to mianownik, ale „mamy wolny termin 30.12” to dopełniacz
    if previous in ("", "termin") and text[: m.start()].rstrip().endswith(":"):
        previous = "data"
    words = f"{ordinal(day, _date_case(previous), 'm')} {MONTHS[month - 1]}"
    if year is not None:
        words += f" {_year(year, 'gen')} roku"
    return words


def _keep_stop(m: re.Match[str], words: str) -> str:
    """Skrót „r.” na końcu zdania zabiera kropkę zdania: trzeba ją oddać."""
    if not m.group(0).endswith("r."):
        return words
    rest = m.string[m.end() :].lstrip()
    return words + "." if not rest or rest[0].isupper() else words


_R = r"(?:\s?(?:roku\b|r\.|r\b))?"


def _numeric_date(m: re.Match[str]) -> str:
    g = m.groupdict()
    day, month = int(g["d"]), int(g["m"])
    if not (1 <= day <= 31 and 1 <= month <= 12):
        return m.group(0)
    return _keep_stop(m, _date(m, day, month, int(g["y"]) if g.get("y") else None))


def _dates(text: str) -> str:
    for pattern in (
        rf"(?<![\d.])(?P<y>(?:19|20)\d\d)-(?P<m>\d\d)-(?P<d>\d\d)(?!\d){_R}",
        rf"(?<![\d.])(?P<d>\d{{1,2}})([./-])(?P<m>\d{{1,2}})\2(?P<y>(?:19|20)\d\d)(?!\d){_R}",
    ):
        text = re.sub(pattern, _numeric_date, text)
    # dzień i miesiąc bez roku tylko tam, gdzie to na pewno data: „dnia 30.12”
    text = re.sub(
        r"(?i)(?:(?<=\bdnia )|(?<=\bdniu )|(?<=\btermin ))(?P<d>\d{1,2})\.(?P<m>\d\d)(?![\d,]|\.\d)",
        _numeric_date,
        text,
    )

    # po słowie o terminie albo przed godziną: „na 5.01”, „30.12 o 9:30”
    day_month = r"(?<![\d.,])(?P<d>[0-3]?\d)\.(?P<m>0[1-9]|1[0-2])(?![\d,]|\.\d)"
    text = re.sub(
        r"(?i)(?:(?<=\bna )|(?<=\bod )|(?<=\bdo )|(?<=\bwizyta )|(?<=\bspotkanie )|(?<=\btermin to ))" + day_month,
        _numeric_date,
        text,
    )
    text = re.sub(day_month + r"(?=\s+o\s+(?:godz\.\s*|godzinie\s+)?\d)", _numeric_date, text)

    def named(m: re.Match[str]) -> str:
        day = int(m["d"])
        if not 1 <= day <= 31:
            return m.group(0)
        year = int(m["y"]) if m["y"] else None
        return _keep_stop(m, _date(m, day, MONTHS.index(m["m"].lower()) + 1, year))

    text = re.sub(
        rf"(?i)(?<![\d.,])(?P<d>\d{{1,2}})\.?\s+(?P<m>{_MONTH})\b(?:\s+(?P<y>(?:19|20)\d\d)(?!\d){_R})?",
        named,
        text,
    )
    return text


def _years(text: str) -> str:
    year = r"(?P<y>(?:19|20)\d\d)(?!\d)"

    def after_word(m: re.Match[str]) -> str:
        """„rok 2026”, „w roku 2026”, „od roku 2026”."""
        word = m["w"].lower()
        previous = _before(m.string, m.start())
        if word == "rok":
            case = "acc" if previous in ("na", "za") else "nom"
        else:
            case = "loc" if previous in ("w", "we", "po") else "gen"
        return f"{m['w']} {_year(int(m['y']), case)}"

    text = re.sub(rf"\b(?P<w>[Rr]ok|[Rr]oku)\s+{year}", after_word, text)

    def before_word(m: re.Match[str]) -> str:
        """„w 2026 roku”, „2026 rok”, „od 2026 r.”."""
        previous = _before(m.string, m.start())
        word = m["w"]
        if word == "rok":
            return f"{_year(int(m['y']), 'nom')} rok"
        case = "loc" if previous in ("w", "we", "po") else "gen"
        return _keep_stop(m, f"{_year(int(m['y']), case)} roku")

    text = re.sub(rf"(?<![\d.,]){year}\s?(?P<w>roku\b|rok\b|r\.|r\b)", before_word, text)
    # miesiąc i rok: „w grudniu 2026”
    months = (
        "styczeń|styczniu|luty|lutym|marzec|marcu|kwiecień|kwietniu|maj|maju|czerwiec|czerwcu|lipiec|lipcu|"
        f"sierpień|sierpniu|wrzesień|wrześniu|październik|październiku|listopad|listopadzie|grudzień|grudniu|{_MONTH}"
    )
    text = re.sub(
        rf"(?i)\b(?P<m>{months})\s+{year}(?![.,]?\d)",
        lambda m: f"{m['m']} {_year(int(m['y']), 'gen')} roku",
        text,
    )
    return text


# ---------------------------------------------------------------- godziny


def _clock_case(previous: list[str]) -> str:
    """``nom`` „dziewiąta”, ``acc`` „dziewiątą”, ``gen`` „dziewiątej” (także miejscownik)."""
    words = list(previous)
    last = words.pop() if words else ""
    if last in ("godzina", "godz"):
        last = words.pop() if words else ""
        if last in ("", "jest", "to"):
            return "nom"
    elif last == "godzinę":
        return "acc"
    elif last in ("godzinie", "godziny", "godzinach", "godzinami"):
        return "gen"
    if last in ("o", "od", "do", "po", "około", "przy", "koło"):
        return "gen"
    if last.startswith(("zapropon", "proponuj", "wybier", "umawia")) or last in (
        "na",
        "przed",
        "między",
        "pomiędzy",
        "a",
        "przez",
    ):
        return "acc"
    return "nom"


def _minutes(m: int) -> str:
    if not m:
        return ""
    return f" zero {cardinal(m)}" if m < 10 else f" {cardinal(m, 'nom', 'f')}"


def _clock(hour: int, minute: int, case: str, style: str) -> str:
    if hour == 24:
        hour = 0
    if style == "potocznie" and minute and minute % 5 == 0:
        now = hour % 12 or 12
        following = (hour + 1) % 12 or 12
        if minute == 30:
            return f"wpół do {ordinal(following, 'gen', 'f')}"
        if minute < 30:
            part = "kwadrans" if minute == 15 else cardinal(minute)
            return f"{part} po {ordinal(now, 'gen', 'f')}"
        part = "kwadrans" if minute == 45 else cardinal(60 - minute)
        return f"za {part} {ordinal(following, 'nom', 'f')}"
    if hour == 0:
        if not minute:
            return "północy" if case == "gen" else "północ"
        return f"zero{_minutes(minute)}"
    return ordinal(hour, case, "f") + _minutes(minute)


def _hour_word(previous: str, written: str) -> str:
    """Skrót „godz.” w odpowiednim przypadku: „o godzinie”, „na godzinę”, „od godziny”."""
    if previous in ("o", "po", "przy"):
        word = "godzinie"
    elif previous in ("na",):
        word = "godzinę"
    elif previous in ("od", "do", "około", "koło"):
        word = "godziny"
    elif previous in ("przed", "między"):
        word = "godziną"
    else:
        word = "godzina"
    return word.capitalize() if written[0].isupper() else word


_HM = r"(?:[01]?\d|2[0-4]):[0-5]\d"


def _times(text: str, style: str) -> str:
    # „godz. 9.30” i „o 9.30” to też godzina
    text = re.sub(
        r"(?i)((?:\bo|\bgodz\.|\bgodzin[aęy]|\bgodzinie)\s+)([01]?\d|2[0-3])\.([0-5]\d)(?!\d|[.,]\d)",
        r"\1\2:\3",
        text,
    )

    def abbreviation(m: re.Match[str]) -> str:
        previous = _before(m.string, m.start())
        rest = m.string[m.end() :]
        if re.match(r"\s*\d{1,2}(:\d\d)?\s*-\s*\d", rest):
            word = "godzinach" if previous == "w" else "godziny"
        else:
            word = _hour_word(previous, m.group(0))
        return word

    # tylko przed liczbą: „2 godz.” obsługują jednostki
    text = re.sub(r"(?i)\bgodz\.?(?=\s*\d{1,2}(?!\d))", abbreviation, text)

    def span(m: re.Match[str]) -> str:
        first = (int(m["h1"]), int(m["m1"] or 0))
        second = (int(m["h2"]), int(m["m2"] or 0))
        if first[0] > 24 or second[0] > 24:
            return m.group(0)
        words = _previous(m.string, m.start(), 2)
        previous = words[-1] if words else ""
        if previous in ("między", "pomiędzy"):
            return f"{_clock(*first, 'acc', style)} a {_clock(*second, 'acc', style)}"
        start = _clock(*first, "gen", style)
        end = _clock(*second, "gen", style)
        return f"{start} do {end}" if previous == "od" else f"od {start} do {end}"

    both = (
        r"(?<![\d:.,])(?P<h1>\d{1,2})(?::(?P<m1>[0-5]\d))?\s?-\s?(?P<h2>\d{1,2})(?::(?P<m2>[0-5]\d))?(?![\d:]|[.,]\d)"
    )
    # z minutami to na pewno godziny, same liczby tylko po słowie „godziny”, „godzinach”
    text = re.sub(
        r"(?<![\d:.,])(?P<h1>\d{1,2}):(?P<m1>[0-5]\d)\s?-\s?(?P<h2>\d{1,2}):(?P<m2>[0-5]\d)(?![\d:])",
        span,
        text,
    )
    text = re.sub(r"(?i)(?:(?<=\bgodzinach )|(?<=\bgodziny )|(?<=\bgodz\. ))" + both, span, text)
    # po dniu tygodnia: „od poniedziałku do piątku 9-17”
    text = re.sub(
        r"(?i)(?:(?<=piątku )|(?<=soboty )|(?<=sobotę )|(?<=sobota )|(?<=niedzieli )|(?<=niedzielę ))" + both,
        span,
        text,
    )

    last_case = "nom"

    def exact(m: re.Match[str]) -> str:
        nonlocal last_case
        previous = _previous(m.string, m.start(), 3)
        # w wyliczeniu „na 9:30 albo 11:00” druga godzina ma ten sam przypadek co pierwsza
        chained = not previous or previous[-1] in ("i", "albo", "lub", "czy")
        listed = chained and re.search(r"(?:,|\bi|\balbo|\blub|\bczy)\s*$", m.string[: m.start()])
        case = last_case if listed else _clock_case(previous)
        last_case = case
        return _clock(int(m["h"]), int(m["m"]), case, style)

    text = re.sub(rf"(?<![\d:])(?={_HM}(?![\d:]))(?P<h>\d{{1,2}}):(?P<m>\d\d)(?::00)?", exact, text)

    def whole(m: re.Match[str]) -> str:
        previous = _previous(m.string, m.start(), 3)
        return ordinal(int(m["h"]), _clock_case(previous), "f") if int(m["h"]) else "zero"

    # sama godzina: po słowie „godzina” w dowolnym przypadku
    text = re.sub(
        r"(?i)(?:(?<=\bgodzina )|(?<=\bgodzinę )|(?<=\bgodzinie )|(?<=\bgodziny )|(?<=\bgodz\. ))"
        r"(?P<h>[01]?\d|2[0-4])(?![\d:]|[.,]\d)(?!\s*(?:pracy|zegarow))",
        whole,
        text,
    )
    # „o 9”, ale nie „o 5 minut” ani „o 10%”
    text = re.sub(
        r"(?i)(?<=\bo )(?P<h>[01]?\d|2[0-3])(?!\s?[%\d:]|[.,]\d)"
        r"(?=\s*(?:$|[.,;!?)]|(?:rano|wieczorem|po południu|w nocy|i|lub|albo|czy|w|na|we)\b))",
        whole,
        text,
    )
    return text


# ---------------------------------------------------------------- kwoty i jednostki

_NUMBER = r"(?:\d{1,3}(?:[ .]\d{3})+(?!\d)|\d+)"
_SCALE = {"tys": 1000, "mln": 1_000_000, "mld": 1_000_000_000}


def _value(number: str) -> int:
    return int(re.sub(r"\D", "", number))


def _scaled(whole: str, fraction: str, scale: str) -> tuple[int, str]:
    """„1,5 tys.” to 1500."""
    factor = _SCALE.get(scale.lower().rstrip("."), 1) if scale else 1
    value = _value(whole) * factor
    if fraction and factor > 1:
        value += int(fraction) * factor // 10 ** len(fraction)
        fraction = ""
    return value, fraction


def _measure(m: re.Match[str], unit: Unit, sign: str, whole: str, fraction: str, scale: str) -> str:
    value, fraction = _scaled(whole, fraction, scale)
    case = _unit_case(_before(m.string, m.start()))
    minus = "minus " if sign else ""
    if value >= LIMIT:
        return f"{minus}{digits(str(value))} {unit.many}"
    words = minus + _amount(value, fraction, unit, case)
    # kropka skrótu na końcu zdania jest też kropką zdania
    if m.group(0).endswith("."):
        rest = m.string[m.end() :].lstrip()
        if not rest or rest[0].isupper():
            words += "."
    return words


_SIGN = r"(?:(?<![\w.,-])(?P<sign>-))?(?<![\d.,])"
_VALUE = rf"(?P<whole>{_NUMBER})(?:[,.](?P<fraction>\d{{1,2}})(?!\d))?"
_SCALES = r"(?:\s?(?P<scale>tys\.?|mln|mld))?"


def _money(text: str) -> str:
    names = "|".join(sorted((re.escape(c) for c in CURRENCIES if c not in "€$£"), key=len, reverse=True))

    def suffix(m: re.Match[str]) -> str:
        unit = CURRENCIES[m["currency"].lower()]
        return _measure(m, unit, m["sign"] or "", m["whole"], m["fraction"] or "", m["scale"] or "")

    text = re.sub(
        rf"(?i){_SIGN}{_VALUE}{_SCALES}\s?(?P<currency>(?:{names})(?!\w)|[€$£])",
        suffix,
        text,
    )

    def prefix(m: re.Match[str]) -> str:
        unit = CURRENCIES[m["currency"]]
        return _measure(m, unit, "", m["whole"], m["fraction"] or "", m["scale"] or "")

    return re.sub(rf"(?P<currency>[€$£])\s?{_VALUE}{_SCALES}", prefix, text)


def _units(text: str) -> str:
    names = "|".join(sorted((re.escape(u) for u in UNITS), key=len, reverse=True))

    def one(m: re.Match[str]) -> str:
        unit = UNITS[m["unit"].rstrip(".")]
        return _measure(m, unit, m["sign"] or "", m["whole"], m["fraction"] or "", m["scale"] or "")

    return re.sub(
        rf"{_SIGN}{_VALUE}{_SCALES}\s?(?P<unit>(?:%|°C|(?:{names})(?![\w/]))(?:(?<=godz)\.|(?<=min)\.|(?<=sek)\.)?)",
        one,
        text,
    )


def _floors(text: str) -> str:
    cases = {"piętro": "nom", "piętrze": "loc", "piętra": "gen", "piętrem": "ins"}

    def floor(m: re.Match[str]) -> str:
        noun = m["noun"].lower()
        return f"{ordinal(int(m['n']), cases[noun], 'n')} {m['noun']}"

    text = re.sub(r"(?i)(?<![\d.,])(?P<n>\d{1,3})\.?\s+(?P<noun>piętr(?:o|ze|a|em))\b", floor, text)
    return re.sub(
        r"(?i)\b(?P<noun>piętr(?:o|ze|a|em))\s+(?P<n>\d{1,3})(?![\d]|[.,]\d)",
        lambda m: f"{m['noun']} {ordinal(int(m['n']), cases[m['noun'].lower()], 'n')}",
        text,
    )


# ---------------------------------------------------------------- numery


def _groups(number: str) -> str:
    """Numer czytany po cyfrze, z przerwami tam, gdzie były w zapisie albo co trzy cyfry."""
    plus = number.strip().startswith("+")
    parts = [p for p in re.split(r"[ \-()]+", number.strip(" +-()")) if p]
    if len(parts) == 1 and len(parts[0]) > 5:
        one = parts[0]
        parts = [one[i : i + 3] for i in range(0, len(one), 3)]
        if len(parts[-1]) == 1:
            parts[-2:] = [parts[-2][:2], parts[-2][2:] + parts[-1]]
    words = ", ".join(digits(p) for p in parts)
    return f"plus {words}" if plus else words


def _identifiers(text: str) -> str:
    # telefon z kierunkowym albo w trójkach, kod pocztowy, konto bankowe
    text = re.sub(
        r"(?<![\w+])\+\d{1,3}(?:[ \-]?\(?\d{2,4}\)?){2,4}(?!\d)",
        lambda m: _groups(m.group(0)),
        text,
    )
    text = re.sub(
        r"(?<![\d.,\-])\d{2}[ \-]\d{3}[ \-]\d{2}[ \-]\d{2}(?![\d]|[.,]\d)", lambda m: _groups(m.group(0)), text
    )
    text = re.sub(r"(?<![\d\-])\d{2}-\d{3}(?![\d\-])", lambda m: _groups(m.group(0)), text)
    text = re.sub(r"(?<!\d)\d{2}(?: \d{4}){6}(?!\d)", lambda m: _groups(m.group(0)), text)
    text = re.sub(r"(?<![\d.,])\d{3}[ \-]\d{3}[ \-]\d{3}(?![\d]|[.,]\d)", lambda m: _groups(m.group(0)), text)
    labels = (
        r"numer(?:u|em|ze)?|kod(?:u|em|zie)?|PESEL|NIP|REGON|KRS|konto|konta|telefon(?:u|em)?|PIN|VIN|"
        r"zamówieni[ae]|faktur[ya]|polis[ya]|sprawy|klienta|zgłoszenia|rezerwacji"
    )

    def labelled(m: re.Match[str]) -> str:
        number = m["number"]
        count = sum(c.isdecimal() for c in number)
        if count < 3:
            return m.group(0)
        return f"{m['label']}{m['gap']}{_groups(number)}"

    return re.sub(
        rf"(?i)\b(?P<label>{labels})(?P<gap>(?:\s+(?:to|jest))?\s*:?\s*)"
        r"(?P<number>\d+(?:[ \-]\d+)*)(?![\d/]|[.,]\d|\s?[%°])",
        labelled,
        text,
    )


def _codes(text: str) -> str:
    """Cyfry sklejone z literami (A4, ABC-123, adresy) i numery z ukośnikiem czytane po jednej."""
    text = re.sub(r"(?<![\d/])24/7(?![\d/])", "dwadzieścia cztery na siedem", text)
    text = re.sub(r"(?<![\d/])1/2(?![\d/])", "pół", text)
    text = re.sub(
        r"\d+(?:/\d+)+",
        lambda m: " łamane przez ".join(digits(p) if len(p) > 2 else cardinal(int(p)) for p in m.group(0).split("/")),
        text,
    )

    def token(m: re.Match[str]) -> str:
        word = m.group(0)
        if not (re.search(r"[^\W\d_]", word) and re.search(r"\d", word)):
            return word
        # „5-minutowy”, „100-lecie” zostają dla dalszych reguł
        if re.fullmatch(r"\d+-[^\W\d_]+", word):
            return word
        return re.sub(r"\d+", lambda d: f" {digits(d.group(0))} ", word).strip(" -").replace("  ", " ")

    return re.sub(r"[\w@][\w@.\-]*[\w]", token, text)


# ---------------------------------------------------------------- pozostałe liczby


def _ranges(text: str) -> str:
    def span(m: re.Match[str]) -> str:
        previous = _before(m.string, m.start())
        noun = _next(m.string, m.end())
        gender = _gender(noun)
        first, second = int(m["a"]), int(m["b"])
        end = cardinal(second, "gen", gender)
        if previous in _ACC_BEFORE:
            return f"{cardinal(first, 'acc', gender)} do {end}"
        start = cardinal(first, "gen", gender)
        return f"{start} do {end}" if previous == "od" else f"od {start} do {end}"

    return re.sub(r"(?<![\d.,\-])(?P<a>\d{1,6})\s?-\s?(?P<b>\d{1,6})(?![\d\-]|[.,]\d)", span, text)


def _plain(text: str) -> str:
    # przymiotnik złożony: „5-minutowy” to „pięciominutowy”
    def compound(m: re.Match[str]) -> str:
        n = int(m["n"])
        stem = {1: "jedno", 2: "dwu", 3: "trzy", 4: "cztero", 100: "stu"}.get(n)
        if stem is None:
            word = cardinal(n, "gen")
            stem = word[:-1] + "o" if word.endswith("u") else word
        return f"{stem.replace(' ', '')}{m['rest']}"

    text = re.sub(r"(?<![\d.,])(?P<n>\d{1,3})-(?P<rest>[^\W\d_]{3,})", compound, text)

    def decimal(m: re.Match[str]) -> str:
        noun = _next(m.string, m.end())
        gender = _gender(noun)
        minus = "minus " if m["sign"] else ""
        return minus + _decimal(_value(m["whole"]), m["fraction"], gender, bool(noun))

    text = re.sub(
        rf"{_SIGN}(?P<whole>{_NUMBER}),(?P<fraction>\d+)",
        decimal,
        text,
    )

    def dotted(m: re.Match[str]) -> str:
        return " kropka ".join(cardinal(int(p)) if len(p) <= 3 else digits(p) for p in m.group(0).split("."))

    text = re.sub(r"(?<![\d.])\d{1,2}(?:\.\d{1,2})+(?![\d])", dotted, text)

    def integer(m: re.Match[str]) -> str:
        raw = m["n"]
        minus = "minus " if m["sign"] else ""
        compact = re.sub(r"\D", "", raw)
        if len(compact) >= 9 or (len(compact) > 1 and compact[0] == "0"):
            return minus + _groups(raw)
        noun = _next(m.string, m.end())
        previous = _before(m.string, m.start())
        case = _case_for(previous, noun)
        gender = _agreeing(noun, int(compact), case) if noun else "m"
        return minus + cardinal(int(compact), case, gender)

    return re.sub(rf"{_SIGN}(?P<n>\d{{1,3}}(?:[ .]\d{{3}})+(?!\d)|\d+)", integer, text)


def _rest(text: str) -> str:
    """Zabezpieczenie: żadna cyfra ani inny znak liczbowy nie trafia do syntezy."""
    text = re.sub(r"\d+", lambda m: f" {digits(m.group(0))} ", text)
    return "".join(" " if unicodedata.category(c).startswith("N") else c for c in text)


def spoken(text: str, hour_style: str = "oficjalnie", language: str = "pl") -> str:
    """Tekst gotowy do syntezy mowy, w języku rozmowy (``pl`` albo ``en``)."""
    if not text:
        return ""
    style = hour_style if hour_style in HOUR_STYLES else HOUR_STYLES[0]
    if language == "en":
        text = _rest(spoken_en(_strip_markup(text, ".5", " and a half"), style))
    else:
        text = _clean(text)
        steps: tuple[Callable[[str], str], ...] = (
            _dates,
            _years,
            lambda t: _times(t, style),
            _money,
            _units,
            _floors,
            _identifiers,
            _codes,
            _ranges,
            _plain,
            _rest,
        )
        for step in steps:
            text = step(text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" +([.,;:!?])", r"\1", text)
    return text.strip()
