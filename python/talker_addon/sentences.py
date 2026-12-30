# SPDX-License-Identifier: Apache-2.0
"""Podział wypowiedzi na zdania: pierwsze słychać od razu, a każde przechodzi osobno przez ``Speech.say``."""

from __future__ import annotations

import re

_SHORT = frozenset(
    "godz r ok ul nr tel np dr lek prof inż mgr św al pl os dn tj m.in pt mr mrs ms st e.g i.e a.m p.m no".split()
)
MAX_SENTENCE = 240


def _ends_sentence(before: str) -> bool:
    word = before.rstrip(".").rsplit(None, 1)[-1:] or [""]
    low = word[0].lower()
    return low not in _SHORT and not (len(low) == 1 and low.isalpha())


def _wrap(sentence: str) -> list[str]:
    """Bardzo długie zdanie tniemy po przecinku, a w ostateczności po spacji."""
    parts = []
    while len(sentence) > MAX_SENTENCE:
        cut = sentence.rfind(", ", 40, MAX_SENTENCE) + 1 or sentence.rfind(" ", 40, MAX_SENTENCE)
        cut = cut if cut > 0 else MAX_SENTENCE
        parts.append(sentence[:cut].strip())
        sentence = sentence[cut:].strip()
    return [*parts, sentence] if sentence else parts


def sentences(text: str) -> list[str]:
    result: list[str] = []
    for line in text.splitlines():
        start = 0
        for found in re.finditer(r"[.!?…]+[\"”)]*\s+(?=[\"„“(]?[^\Wa-ząćęłńóśźż_])", line):
            if found.group(0).startswith(".") and not _ends_sentence(line[start : found.start() + 1]):
                continue
            result += _wrap(line[start : found.end()].strip())
            start = found.end()
        result += _wrap(line[start:].strip())
    return [s for s in result if any(c.isalnum() for c in s)]
