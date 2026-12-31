# SPDX-License-Identifier: Apache-2.0
"""Podział na zdania i sprawdzanie odpowiedzi reżysera. Działa bez XBPM."""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from talker_addon import director  # noqa: E402
from talker_addon.sentences import MAX_SENTENCE, sentences  # noqa: E402


@pytest.mark.parametrize(
    ("text", "parts"),
    [
        ("Dzień dobry. Czym mogę pomóc?", ["Dzień dobry.", "Czym mogę pomóc?"]),
        ("Proszę przyjść o godz. 9. Do widzenia!", ["Proszę przyjść o godz. 9.", "Do widzenia!"]),
        ("Termin to 5. stycznia o 9.30. Pasuje?", ["Termin to 5. stycznia o 9.30.", "Pasuje?"]),
        ("Ul. Długa 5, lek. Anna K. Nowak czeka.", ["Ul. Długa 5, lek. Anna K. Nowak czeka."]),
        ("Mr. Smith, at 9 a.m. Monday. See you.", ["Mr. Smith, at 9 a.m. Monday.", "See you."]),
        ("Raz\n\nDwa", ["Raz", "Dwa"]),
        ("  …  ", []),
    ],
)
def test_sentences(text: str, parts: list[str]) -> None:
    assert sentences(text) == parts


def test_long_sentence_is_cut() -> None:
    parts = sentences("Mamy do wyboru, " + "bardzo długą listę rzeczy, " * 30 + "koniec.")
    assert len(parts) > 1 and all(len(p) <= MAX_SENTENCE for p in parts)


def field(key: str, kind: str, **extra: Any) -> dict[str, Any]:
    return {"key": key, "name": key, "type": kind, "required": False, "hint": "", "options": [], **extra}


CONVERSATION = {
    "language": "pl",
    "goal": "Cel",
    "forbidden": "",
    "style": "",
    "fields": [
        field("d", "date"),
        field("t", "time"),
        field("n", "number"),
        field("a", "amount"),
        field("p", "phone"),
        field("e", "email"),
        field("b", "boolean"),
        field("c", "choice", options=["Rano", "Wieczorem"]),
        field("x", "text", required=True),
    ],
}


def parsed(values: dict[str, Any], **extra: Any) -> dict[str, Any]:
    found = director.parse(json.dumps({"say": "ok", "fields": values, **extra}), CONVERSATION)
    assert found
    return found


def test_values_are_checked() -> None:
    good = {
        "d": "2027-01-05",
        "t": "9:30",
        "n": "12,5",
        "a": "150 zł",
        "p": "600 100 200",
        "e": "jan@example.com",
        "b": False,
        "c": "rano",
        "x": "  dwie   spacje ",
    }
    assert parsed(good)["fields"] == {**good, "t": "09:30", "c": "Rano", "x": "dwie spacje"}
    bad = {"d": "5 stycznia", "t": "25:00", "n": "dużo", "a": "tanio", "p": "abc", "e": "jan", "b": "tak", "c": "noc"}
    assert parsed({**bad, "x": "", "inne": "1"})["fields"] == {}
    assert parsed({"x": ["a"], "n": True})["fields"] == {}
    assert len(parsed({"x": "a" * 5000})["fields"]["x"]) == director.MAX_TEXT


def test_answer_without_text_is_refused() -> None:
    for bad in ("", "tekst", "[1]", '{"say": ""}', '{"say": 5}', "{" * 5000):
        assert director.parse(bad, CONVERSATION) is None
    assert parsed({}, end="kasuj")["end"] == ""
    assert director.complete(CONVERSATION, {"x": "1"}) and not director.complete(CONVERSATION, {})


def test_prompt_has_only_the_conversation() -> None:
    owned = {**CONVERSATION, "owner_id": "u-1", "processes": [{"id": "p", "name": "Kartoteka"}], "name": "Tajna"}
    transcript = [{"who": "guest", "text": "Cześć", "sentences": []}]
    text = director.prompt(owned, transcript, {}, dt.date(2026, 12, 30))
    assert "Kartoteka" not in text and "u-1" not in text and "Tajna" not in text
    assert "2026-12-30 (Wednesday)" in text


def test_a_date_without_a_year_is_the_nearest_one() -> None:
    assert "without a year means the nearest such date" in director.system_prompt("pl")


def test_the_agent_speaks_as_its_voice() -> None:
    conversation = {"fields": [{"key": "dzien", "name": "Dzień", "type": "text"}]}
    assert director.summary(conversation, "pl", {"dzien": "x"}).startswith("Sprawdźmy, czy dobrze zapisałem.")
    assert director.summary(conversation, "pl", {"dzien": "x"}, True).startswith("Sprawdźmy, czy dobrze zapisałam.")
    assert "with a male voice" in director.system_prompt("pl")
    assert "with a female voice" in director.system_prompt("pl", female=True)
