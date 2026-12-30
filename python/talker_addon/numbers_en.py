# SPDX-License-Identifier: Apache-2.0
"""Liczby słowami po angielsku (brytyjskie „one hundred and fifty”)."""

from __future__ import annotations

ONES = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen"
).split()
TENS = ("", "", *"twenty thirty forty fifty sixty seventy eighty ninety".split())
GROUPS = ((10**9, "billion"), (10**6, "million"), (1000, "thousand"))
LIMIT = 10**12
_ORDINALS = {
    "one": "first",
    "two": "second",
    "three": "third",
    "five": "fifth",
    "eight": "eighth",
    "nine": "ninth",
    "twelve": "twelfth",
}


def digits(text: str) -> str:
    """Cyfra po cyfrze."""
    return " ".join(ONES[int(c)] for c in text if c.isdigit())


def _below_thousand(n: int) -> str:
    hundreds, rest = divmod(n, 100)
    words = [f"{ONES[hundreds]} hundred"] if hundreds else []
    if rest:
        if hundreds:
            words.append("and")
        if rest < 20:
            words.append(ONES[rest])
        else:
            tens, one = divmod(rest, 10)
            words.append(TENS[tens] + (f"-{ONES[one]}" if one else ""))
    return " ".join(words)


def cardinal(n: int) -> str:
    if n < 0:
        return f"minus {cardinal(-n)}"
    if n >= LIMIT:
        return digits(str(n))
    if n == 0:
        return "zero"
    words = []
    for size, name in GROUPS:
        count, n = divmod(n, size)
        if count:
            words.append(f"{_below_thousand(count)} {name}")
    if n:
        if words and n < 100:
            words.append("and")
        words.append(_below_thousand(n))
    return " ".join(words)


def ordinal(n: int) -> str:
    text = cardinal(n)
    cut = max(text.rfind(" "), text.rfind("-")) + 1
    head, last = text[:cut], text[cut:]
    if last in _ORDINALS:
        return head + _ORDINALS[last]
    if last.endswith("y"):
        return head + last[:-1] + "ieth"
    return head + last + "th"


def year(n: int) -> str:
    """„twenty twenty-six”, „two thousand and five”, „nineteen oh five”."""
    century, rest = divmod(n, 100)
    if 2000 <= n < 2010 or n < 1100 or n >= 2100:
        return cardinal(n)
    if not rest:
        return f"{cardinal(century)} hundred"
    if rest < 10:
        return f"{cardinal(century)} oh {ONES[rest]}"
    return f"{cardinal(century)} {cardinal(rest)}"
