# SPDX-License-Identifier: Apache-2.0
"""Liczebniki polskie: główne i porządkowe z odmianą.

Przypadki: ``nom`` (mianownik), ``gen`` (dopełniacz, w liczbie mnogiej także miejscownik), ``acc`` (biernik),
``ins`` (narzędnik), ``loc`` (miejscownik). Rodzaje: ``m``, ``mp`` (męskoosobowy), ``f``, ``n``.
"""

from __future__ import annotations

ONES = ("zero", "jeden", "dwa", "trzy", "cztery", "pięć", "sześć", "siedem", "osiem", "dziewięć")
TEENS = (
    "dziesięć",
    "jedenaście",
    "dwanaście",
    "trzynaście",
    "czternaście",
    "piętnaście",
    "szesnaście",
    "siedemnaście",
    "osiemnaście",
    "dziewiętnaście",
)
TENS = (
    "",
    "",
    "dwadzieścia",
    "trzydzieści",
    "czterdzieści",
    "pięćdziesiąt",
    "sześćdziesiąt",
    "siedemdziesiąt",
    "osiemdziesiąt",
    "dziewięćdziesiąt",
)
HUNDREDS = (
    "",
    "sto",
    "dwieście",
    "trzysta",
    "czterysta",
    "pięćset",
    "sześćset",
    "siedemset",
    "osiemset",
    "dziewięćset",
)

_GEN_ONES = ("zera", "", "dwóch", "trzech", "czterech", "pięciu", "sześciu", "siedmiu", "ośmiu", "dziewięciu")
_GEN_TEENS = (
    "dziesięciu",
    "jedenastu",
    "dwunastu",
    "trzynastu",
    "czternastu",
    "piętnastu",
    "szesnastu",
    "siedemnastu",
    "osiemnastu",
    "dziewiętnastu",
)
_GEN_TENS = (
    "",
    "",
    "dwudziestu",
    "trzydziestu",
    "czterdziestu",
    "pięćdziesięciu",
    "sześćdziesięciu",
    "siedemdziesięciu",
    "osiemdziesięciu",
    "dziewięćdziesięciu",
)
_GEN_HUNDREDS = (
    "",
    "stu",
    "dwustu",
    "trzystu",
    "czterystu",
    "pięciuset",
    "sześciuset",
    "siedmiuset",
    "ośmiuset",
    "dziewięciuset",
)
_INS_ONES = (
    "zerem",
    "",
    "dwoma",
    "trzema",
    "czterema",
    "pięcioma",
    "sześcioma",
    "siedmioma",
    "ośmioma",
    "dziewięcioma",
)

#: jedynka samodzielna (w liczbach złożonych, np. 21, zostaje „jeden”)
_ONE = {
    "m": {"nom": "jeden", "gen": "jednego", "acc": "jeden", "ins": "jednym", "loc": "jednym"},
    "mp": {"nom": "jeden", "gen": "jednego", "acc": "jednego", "ins": "jednym", "loc": "jednym"},
    "f": {"nom": "jedna", "gen": "jednej", "acc": "jedną", "ins": "jedną", "loc": "jednej"},
    "n": {"nom": "jedno", "gen": "jednego", "acc": "jedno", "ins": "jednym", "loc": "jednym"},
}

#: (nazwa w mianowniku l.poj., dopełniacz, narzędnik, mianownik l.mn., dopełniacz l.mn., narzędnik l.mn.)
_GROUPS = (
    ("tysiąc", "tysiąca", "tysiącem", "tysiące", "tysięcy", "tysiącami"),
    ("milion", "miliona", "milionem", "miliony", "milionów", "milionami"),
    ("miliard", "miliarda", "miliardem", "miliardy", "miliardów", "miliardami"),
)

LIMIT = 10**12


def plural_kind(n: int) -> str:
    """``one`` (1), ``few`` (2-4, 22-24...), ``many`` (reszta)."""
    if n == 1:
        return "one"
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return "few"
    return "many"


def _triple(n: int, case: str, gender: str) -> list[str]:
    """Słowa dla 1-999 w liczbie złożonej."""
    words: list[str] = []
    hundreds, rest = divmod(n, 100)
    tens, ones = divmod(rest, 10)
    oblique = case in ("gen", "loc", "ins") or (gender == "mp" and case in ("nom", "acc"))
    if hundreds:
        words.append((_GEN_HUNDREDS if oblique else HUNDREDS)[hundreds])
    if tens == 1:
        teen = _GEN_TEENS[ones] if oblique else TEENS[ones]
        if case == "ins":
            teen = _GEN_TEENS[ones][:-1] + "oma"
        words.append(teen)
        return words
    if tens:
        word = (_GEN_TENS if oblique else TENS)[tens]
        if case == "ins":
            word = _GEN_TENS[tens][:-1] + "oma"
        words.append(word)
    if not ones:
        return words
    if ones == 1:
        words.append("jeden")
    elif case == "ins":
        words.append("dwiema" if ones == 2 and gender == "f" else _INS_ONES[ones])
    elif oblique:
        words.append(_GEN_ONES[ones])
    elif ones == 2 and gender == "f":
        words.append("dwie")
    else:
        words.append(ONES[ones])
    return words


def cardinal(n: int, case: str = "nom", gender: str = "m") -> str:
    if n < 0:
        return "minus " + cardinal(-n, case, gender)
    if n >= LIMIT:
        return digits(str(n))
    if n == 0:
        return {"gen": "zera", "ins": "zerem", "loc": "zerze"}.get(case, "zero")
    if n == 1:
        return _ONE[gender][case]
    words: list[str] = []
    rest = n
    for power in (3, 2, 1):
        count, rest = divmod(rest, 1000**power)
        if not count:
            continue
        sg, gen_sg, ins_sg, few, gen_pl, ins_pl = _GROUPS[power - 1]
        kind = plural_kind(count)
        if count > 1:
            words += _triple(count, "nom" if case == "acc" else case, "m")
        if case in ("gen", "loc"):
            words.append(gen_sg if count == 1 else gen_pl)
        elif case == "ins":
            words.append(ins_sg if count == 1 else ins_pl)
        else:
            words.append(sg if count == 1 else few if kind == "few" else gen_pl)
    if rest:
        words += _triple(rest, case, gender)
    return " ".join(words)


_ORD_ONES = (
    "zerowy",
    "pierwszy",
    "drugi",
    "trzeci",
    "czwarty",
    "piąty",
    "szósty",
    "siódmy",
    "ósmy",
    "dziewiąty",
)
_ORD_TEENS = (
    "dziesiąty",
    "jedenasty",
    "dwunasty",
    "trzynasty",
    "czternasty",
    "piętnasty",
    "szesnasty",
    "siedemnasty",
    "osiemnasty",
    "dziewiętnasty",
)
_ORD_TENS = (
    "",
    "",
    "dwudziesty",
    "trzydziesty",
    "czterdziesty",
    "pięćdziesiąty",
    "sześćdziesiąty",
    "siedemdziesiąty",
    "osiemdziesiąty",
    "dziewięćdziesiąty",
)
_ORD_HUNDREDS = (
    "",
    "setny",
    "dwusetny",
    "trzechsetny",
    "czterechsetny",
    "pięćsetny",
    "sześćsetny",
    "siedemsetny",
    "osiemsetny",
    "dziewięćsetny",
)
_ORD_THOUSANDS = (
    "",
    "tysięczny",
    "dwutysięczny",
    "trzytysięczny",
    "czterotysięczny",
    "pięciotysięczny",
    "sześciotysięczny",
    "siedmiotysięczny",
    "ośmiotysięczny",
    "dziewięciotysięczny",
)


def _inflect(word: str, case: str, gender: str) -> str:
    """Odmiana przymiotnikowa liczebnika porządkowego podanego w mianowniku rodzaju męskiego."""
    soft = word.endswith("i")  # drugi, trzeci
    stem = word[:-1]
    # po k i g zostaje „i”: drugiego, drugim; trzeci: trzeciego, trzecim, trzecia, trzecie
    hard_i = stem.endswith(("g", "k"))
    soft_i = soft and not hard_i
    if gender == "f":
        if case == "nom":
            return stem + ("ia" if soft_i else "a")
        if case in ("acc", "ins"):
            return stem + ("ią" if soft_i else "ą")
        return stem + ("iej" if soft else "ej")
    if gender == "n":
        if case in ("nom", "acc"):
            return stem + ("ie" if soft else "e")
    elif case == "nom" or (case == "acc" and gender == "m"):
        return word
    if case in ("gen", "acc"):
        return stem + ("iego" if soft else "ego")
    return stem + ("im" if soft else "ym")


def ordinal(n: int, case: str = "nom", gender: str = "m") -> str:
    """Liczebnik porządkowy 0-9999. W liczbie złożonej odmieniają się dziesiątki i jedności."""
    if not 0 <= n < 10_000:
        return cardinal(n)
    if n == 0:
        return _inflect("zerowy", case, gender)
    thousands, rest = divmod(n, 1000)
    hundreds, rest = divmod(rest, 100)
    tens, ones = divmod(rest, 10)
    if not hundreds and not rest:
        return _inflect(_ORD_THOUSANDS[thousands], case, gender)
    words = []
    if thousands:
        words.append(cardinal(thousands * 1000))
    if not rest:
        words.append(_inflect(_ORD_HUNDREDS[hundreds], case, gender))
        return " ".join(words)
    if hundreds:
        words.append(HUNDREDS[hundreds])
    if tens == 1:
        words.append(_inflect(_ORD_TEENS[ones], case, gender))
        return " ".join(words)
    if tens:
        words.append(_inflect(_ORD_TENS[tens], case, gender))
    if ones:
        words.append(_inflect(_ORD_ONES[ones], case, gender))
    return " ".join(words)


def digits(text: str) -> str:
    """Cyfry po jednej, np. numer telefonu."""
    return " ".join(ONES[int(c)] for c in text if c.isdecimal())
