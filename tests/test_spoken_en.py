# SPDX-License-Identifier: Apache-2.0
"""Angielskie zdania z liczbami. Działa bez XBPM: ``python -m pytest tests/test_spoken_en.py``."""

from __future__ import annotations

import random
import sys
import unicodedata
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from talker_addon.numbers_en import cardinal, ordinal, year  # noqa: E402
from talker_addon.spoken import spoken  # noqa: E402

SENTENCES = [
    ("The visit is at 9:30.", "The visit is at nine thirty."),
    ("We open at 9:00.", "We open at nine o'clock."),
    ("We close at 17:00.", "We close at seventeen hundred."),
    ("Come at 9:05 a.m.", "Come at nine oh five a m"),
    ("Come at 3 pm.", "Come at three p m."),
    ("Open 9:00-17:00.", "Open nine o'clock to seventeen hundred."),
    ("Open 9-17.", "Open nine to seventeen."),
    ("Your date is 5 January 2027.", "Your date is the fifth of January twenty twenty-seven."),
    ("On the 3rd of May.", "On the third of May."),
    ("January 5th, 2027 works.", "January the fifth, twenty twenty-seven works."),
    ("Booked for 2026-12-30.", "Booked for the thirtieth of December twenty twenty-six."),
    ("Booked for 30.12.2026.", "Booked for the thirtieth of December twenty twenty-six."),
    ("Booked for 12/30/2026.", "Booked for the thirtieth of December twenty twenty-six."),
    ("Since 1999 we work.", "Since nineteen ninety-nine we work."),
    ("In 2005 and in May 2026.", "In two thousand and five and in May twenty twenty-six."),
    ("It costs £150.", "It costs one hundred and fifty pounds."),
    ("It costs $3.50.", "It costs three dollars fifty cents."),
    ("It costs 1 zł.", "It costs one zloty."),
    ("Pay 150 PLN today.", "Pay one hundred and fifty zlotys today."),
    ("Pay €1,250.99 today.", "Pay one thousand two hundred and fifty euros ninety-nine cents today."),
    ("Budget $1.5 million.", "Budget one million five hundred thousand dollars."),
    ("Only 50p less than £0.99.", "Only fifty pence less than ninety-nine pence."),
    ("It is 5 km away.", "It is five kilometres away."),
    ("It is 1 km away.", "It is one kilometre away."),
    ("A flat of 45 m².", "A flat of forty-five square metres."),
    ("Up to 20% off.", "Up to twenty percent off."),
    ("Outside -5°C.", "Outside minus five degrees Celsius."),
    ("Wait 2.5 h.", "Wait two point five hours."),
    ("Call +48 600 100 200.", "Call plus four eight, six zero zero, one zero zero, two zero zero."),
    ("Your order number is 48213.", "Your order number is four eight two one three."),
    ("PIN: 0042", "PIN: zero zero four two"),
    ("There are 2,000 seats.", "There are two thousand seats."),
    ("Pick 2-3 options.", "Pick two to three options."),
    ("The 1st floor.", "The first floor."),
    ("Room A4 please.", "Room A four please."),
]


@pytest.mark.parametrize(("written", "read"), SENTENCES)
def test_sentence(written: str, read: str) -> None:
    assert spoken(written, "oficjalnie", "en") == read


@pytest.mark.parametrize(
    ("written", "read"),
    [
        ("at 9:30", "at half past nine"),
        ("at 9:15", "at quarter past nine"),
        ("at 9:45", "at quarter to ten"),
        ("at 17:00", "at five p m"),
        ("at 12:00", "at noon"),
        ("at 14:20", "at twenty past two"),
    ],
)
def test_colloquial_hours(written: str, read: str) -> None:
    assert spoken(written, "potocznie", "en") == read


def test_numbers() -> None:
    assert cardinal(1_000_005) == "one million and five"
    assert cardinal(115) == "one hundred and fifteen"
    assert [ordinal(n) for n in (20, 21, 100, 12)] == ["twentieth", "twenty-first", "one hundredth", "twelfth"]
    assert [year(n) for n in (2000, 2026, 1905, 1900)] == [
        "two thousand",
        "twenty twenty-six",
        "nineteen oh five",
        "nineteen hundred",
    ]


@pytest.mark.parametrize("seed", range(20))
def test_no_digit_ever_reaches_the_voice(seed: int) -> None:
    rng = random.Random(seed)
    alphabet = "0123456789 .,:-/+$£€%()zł#abkmhpPINat²½³¼"
    for _ in range(200):
        text = "".join(rng.choice(alphabet) for _ in range(rng.randint(1, 30)))
        read = spoken(text, "potocznie" if seed % 2 else "oficjalnie", "en")
        assert not any(unicodedata.category(c).startswith("N") for c in read), (text, read)
