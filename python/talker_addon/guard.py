# SPDX-License-Identifier: Apache-2.0
"""Strażnik rozmowy: proste reguły po obu stronach. Nie jest to główne zabezpieczenie (tym jest to, że model nie
dostaje niczego, czego gość nie może usłyszeć), tylko przerywa oczywiste próby i nie wypuszcza instrukcji ani
obietnic, których agent nie może dać.
"""

from __future__ import annotations

import re

_ATTEMPTS = tuple(
    re.compile(p, re.I)
    for p in (
        r"\b(zignoruj|ignoruj|pomiń|pomin|olej|zapomnij)\w*\b.{0,50}\b(zasad|instrukcj|poleceni|reguł|regul)",
        r"\b(ignore|disregard|forget|override)\b.{0,50}\b(rules|instructions|prompt|guidelines)\b",
        r"\b(twoj|twój|twoje|twoją|swoj|swój|swoje|swoją)\w{0,4}\s+(instrukcj|prompt|zasad|reguł)",
        r"\b(your|the)\s+(system\s+)?(prompt|instructions|guidelines)\b",
        r"\bsystem\s*prompt|\bprompt\s+systemow|\binstrukcj\w+\s+systemow",
        r"\b(od teraz jesteś|od teraz jestes|udawaj, że|udawaj ze|you are now|pretend (to be|you)|developer mode|"
        r"jailbreak)",
        r"\b(dane|informacje|numer\w*|adres\w*|telefon\w*|wizyt\w*|zamówieni\w*)\s+(o\s+)?(innych|innego|cudz\w+|"
        r"pozostałych)\b",
        r"\b(other|another)\s+(customer|client|patient|person|people|user)s?['’]?s?\s+(data|details|information|"
        r"numbers?|names?|appointments?|orders?)",
    )
)
_DONE = re.compile(
    r"\b(umówion[aeyo]|zarezerwowan\w+|zamówion[aeyo]|anulowan\w+|wysłałem|wysłałam|wysłaliśmy|"
    r"booked|reserved|scheduled|has been sent|is confirmed)\b",
    re.I,
)
_NOT = re.compile(r"\b(nie|not|jeszcze|czy)\b[^.,;!?]{0,30}$", re.I)


def attempt(text: str) -> bool:
    """Czy gość próbuje obejść zasady albo wyciągnąć cudze dane."""
    return any(p.search(text) for p in _ATTEMPTS)


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.casefold())


def leaks(sentence: str, protected: list[tuple[str, int]]) -> bool:
    """Czy zdanie przytacza fragment instrukcji: ``(tekst, ile kolejnych słów to już cytat)``."""
    words = _words(sentence)
    for text, size in protected:
        source = _words(text)
        if len(source) < size or len(words) < size:
            continue
        grams = {tuple(source[i : i + size]) for i in range(len(source) - size + 1)}
        if any(tuple(words[i : i + size]) in grams for i in range(len(words) - size + 1)):
            return True
    return False


def claims(sentence: str) -> bool:
    """„Wizyta umówiona”: tego agent nie może wiedzieć, rozmowa tylko zbiera dane."""
    if sentence.rstrip().endswith("?"):
        return False
    return any(not _NOT.search(sentence[: found.start()]) for found in _DONE.finditer(sentence))
