# SPDX-License-Identifier: Apache-2.0
"""Trudne zdania: to, co słyszy rozmówca. Działa bez XBPM: ``python -m pytest tests/test_spoken.py``."""

from __future__ import annotations

import random
import sys
import unicodedata
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from talker_addon.numbers_pl import cardinal, ordinal  # noqa: E402
from talker_addon.spoken import spoken  # noqa: E402

SENTENCES = [
    # godziny, także 9:30
    ("Wizyta o 9:30.", "Wizyta o dziewiątej trzydzieści."),
    ("Wizyta o godz. 9:30.", "Wizyta o godzinie dziewiątej trzydzieści."),
    ("Godzina 9:30 pasuje?", "Godzina dziewiąta trzydzieści pasuje?"),
    ("Umówmy się na 9:30.", "Umówmy się na dziewiątą trzydzieści."),
    ("Na godzinę 9:30 zapraszamy.", "Na godzinę dziewiątą trzydzieści zapraszamy."),
    ("Proszę przyjść przed 9:30", "Proszę przyjść przed dziewiątą trzydzieści"),
    ("Jesteśmy od 9:00 do 17:00.", "Jesteśmy od dziewiątej do siedemnastej."),
    ("Czynne 8:00-16:30.", "Czynne od ósmej do szesnastej trzydzieści."),
    ("Czynne w godzinach 9-17.", "Czynne w godzinach od dziewiątej do siedemnastej."),
    ("Czynne w godz. 9-17.", "Czynne w godzinach od dziewiątej do siedemnastej."),
    ("Spotkanie o 9.30 rano.", "Spotkanie o dziewiątej trzydzieści rano."),
    ("Zadzwonię o 9.", "Zadzwonię o dziewiątej."),
    ("Godzina 21:05.", "Godzina dwudziesta pierwsza zero pięć."),
    ("Start o 0:00.", "Start o północy."),
    ("To o 14:22?", "To o czternastej dwadzieścia dwie?"),
    ("Mogę zaproponować 9:30 albo 11:00.", "Mogę zaproponować dziewiątą trzydzieści albo jedenastą."),
    ("Terminy: 9:30, 10:00 i 14:15.", "Terminy: dziewiąta trzydzieści, dziesiąta i czternasta piętnaście."),
    ("Od poniedziałku do piątku 9-17.", "Od poniedziałku do piątku od dziewiątej do siedemnastej."),
    ("Pon.-pt. 9-17.", "od poniedziałku do piątku od dziewiątej do siedemnastej."),
    # daty i lata
    ("Wizyta 30.12 o 9:30.", "Wizyta trzydziestego grudnia o dziewiątej trzydzieści."),
    ("Mamy wolny termin 5 stycznia.", "Mamy wolny termin piątego stycznia."),
    ("Umówmy się na 5.01.", "Umówmy się na piątego stycznia."),
    ("Termin: 30.12.2026.", "Termin: trzydziesty grudnia dwa tysiące dwudziestego szóstego roku."),
    ("Zapraszamy 2026-01-05", "Zapraszamy piątego stycznia dwa tysiące dwudziestego szóstego roku"),
    ("Dziś jest 30 grudnia.", "Dziś jest trzydziesty grudnia."),
    ("Umowa od 1 maja 2027 r.", "Umowa od pierwszego maja dwa tysiące dwudziestego siódmego roku."),
    ("Przed 3 maja oddzwonimy.", "Przed trzecim maja oddzwonimy."),
    ("Powstaliśmy w 1999 roku.", "Powstaliśmy w tysiąc dziewięćset dziewięćdziesiątym dziewiątym roku."),
    ("Rok 2026 był dobry.", "Rok dwa tysiące dwudziesty szósty był dobry."),
    ("W roku 2000.", "W roku dwutysięcznym."),
    ("W grudniu 2026 zamykamy.", "W grudniu dwa tysiące dwudziestego szóstego roku zamykamy."),
    ("Od 2026 r. Potem koniec.", "Od dwa tysiące dwudziestego szóstego roku. Potem koniec."),
    # kwoty
    ("Cena to 150 zł.", "Cena to sto pięćdziesiąt złotych."),
    ("Koszt 1 250,50 zł", "Koszt tysiąc dwieście pięćdziesiąt złotych pięćdziesiąt groszy"),
    ("Dopłata 1 zł.", "Dopłata jeden złoty."),
    ("Dopłata 2 zł.", "Dopłata dwa złote."),
    ("Dopłata 22 zł.", "Dopłata dwadzieścia dwa złote."),
    ("Od 100 zł do 200 zł", "Od stu złotych do dwustu złotych"),
    ("W cenie 19,99 PLN", "W cenie dziewiętnaście złotych dziewięćdziesiąt dziewięć groszy"),
    ("To 5 EUR i $3", "To pięć euro i trzy dolary"),
    ("Budżet 1,5 mln zł", "Budżet milion pięćset tysięcy złotych"),
    ("Około 2 tys. zł", "Około dwóch tysięcy złotych"),
    ("Tylko 50 gr.", "Tylko pięćdziesiąt groszy."),
    # jednostki, procenty
    ("Do nas jest 5 km.", "Do nas jest pięć kilometrów."),
    ("Rabat do 20%.", "Rabat do dwudziestu procent."),
    ("VAT 23%", "VAT dwadzieścia trzy procent"),
    ("Czekać 1 min", "Czekać jedna minuta"),
    ("Za 1 min oddzwonię.", "Za jedną minutę oddzwonię."),
    ("Po 5 min wrócę.", "Po pięciu minutach wrócę."),
    ("Mieszkanie ma 45 m².", "Mieszkanie ma czterdzieści pięć metrów kwadratowych."),
    ("Trasa 2,5 km.", "Trasa dwa i pół kilometra."),
    ("Na zewnątrz -5°C.", "Na zewnątrz minus pięć stopni Celsjusza."),
    # zwykłe liczby z rzeczownikiem
    ("Mamy 2 godziny.", "Mamy dwie godziny."),
    ("Potrwa 22 minuty.", "Potrwa dwadzieścia dwie minuty."),
    ("Potrwa 1 godzinę.", "Potrwa jedną godzinę."),
    ("Od 2 osób wzwyż.", "Od dwóch osób wzwyż."),
    ("Stolik dla 4 osób.", "Stolik dla czterech osób."),
    ("Przyjdę z 2 osobami.", "Przyjdę z dwiema osobami."),
    ("Zostały 2 miejsca.", "Zostały dwa miejsca."),
    ("Zadzwoń pod 22 123 45 67.", "Zadzwoń pod dwa dwa, jeden dwa trzy, cztery pięć, sześć siedem."),
    ("Mamy 3 klientów.", "Mamy trzech klientów."),
    ("Czekamy w ciągu 14 dni.", "Czekamy w ciągu czternastu dni."),
    ("10-15 minut", "od dziesięciu do piętnastu minut"),
    ("To potrwa za 10-15 minut.", "To potrwa za dziesięć do piętnastu minut."),
    ("Biuro na 3 piętrze.", "Biuro na trzecim piętrze."),
    ("To 3. piętro.", "To trzecie piętro."),
    ("5-minutowa rozmowa", "pięciominutowa rozmowa"),
    ("Pokój 12.", "Pokój dwanaście."),
    ("Wynik 2,75.", "Wynik dwa przecinek siedemdziesiąt pięć."),
    # numery po cyfrze
    (
        "Proszę dzwonić: +48 601 234 567.",
        "Proszę dzwonić: plus cztery osiem, sześć zero jeden, dwa trzy cztery, pięć sześć siedem.",
    ),
    ("Numer 601234567", "Numer sześć zero jeden, dwa trzy cztery, pięć sześć siedem"),
    ("Zamówienia 48213.", "Zamówienia cztery osiem dwa jeden trzy."),
    ("Nr 5", "numer pięć"),
    ("Kod pocztowy 00-950.", "Kod pocztowy zero zero, dziewięć pięć zero."),
    ("PESEL: 02070803628", "PESEL: zero dwa zero, siedem zero osiem, zero trzy sześć, dwa osiem"),
    ("Faktura FV/2026/12", "Faktura FV/dwa zero dwa sześć łamane przez dwanaście"),
    ("Format A4", "Format A cztery"),
    ("Pomoc 24/7.", "Pomoc dwadzieścia cztery na siedem."),
]


@pytest.mark.parametrize(("written", "said"), SENTENCES, ids=[w for w, _ in SENTENCES])
def test_sentence(written: str, said: str) -> None:
    assert spoken(written) == said


@pytest.mark.parametrize(
    ("written", "said"),
    [
        ("Wizyta o 9:30.", "Wizyta o wpół do dziesiątej."),
        ("Godzina 9:15.", "Godzina kwadrans po dziewiątej."),
        ("Będę na 9:45.", "Będę na za kwadrans dziesiąta."),
        ("O 9:00.", "O dziewiątej."),
        ("O 9:22.", "O dziewiątej dwadzieścia dwie."),
        ("O 12:30.", "O wpół do pierwszej."),
    ],
)
def test_colloquial_hours(written: str, said: str) -> None:
    assert spoken(written, "potocznie") == said


def test_text_without_numbers_stays() -> None:
    text = "Dzień dobry, tu asystent. W czym mogę pomóc?"
    assert spoken(text) == text


def test_markdown_is_not_read() -> None:
    assert spoken("**Dzień dobry**\n\n- punkt [link](http://x.pl/a)") == "Dzień dobry\n\npunkt link"


def test_escaped_markdown_from_the_editor() -> None:
    assert spoken("Wizyta 5\\. stycznia o 9:30\\.") == "Wizyta piątego stycznia o dziewiątej trzydzieści."


def test_no_digit_ever_reaches_the_voice() -> None:
    pieces = [
        "o ", "do ", "na ", "zł", " zł", "%", ":", ".", ",", "-", "/", " ", "A", "x@", "r.", " roku", " grudnia",
        "+", "€", "$", "²", "½", "Ⅻ", "³", "４", "٣", "godz. ", " km", " tys.", "numer ", "\n", "(", ")",
    ]  # fmt: skip
    random.seed(7)
    for _ in range(4000):
        text = "".join(
            random.choice(pieces) if random.random() < 0.6 else str(random.randint(0, 10 ** random.randint(1, 15)))
            for _ in range(random.randint(1, 9))
        )
        said = spoken(text, random.choice(["oficjalnie", "potocznie"]))
        assert not [c for c in said if unicodedata.category(c).startswith("N")], (text, said)


@pytest.mark.parametrize(
    ("number", "case", "gender", "words"),
    [
        (0, "nom", "m", "zero"),
        (1, "acc", "f", "jedną"),
        (2, "nom", "f", "dwie"),
        (5, "ins", "m", "pięcioma"),
        (21, "nom", "f", "dwadzieścia jeden"),
        (115, "gen", "m", "stu piętnastu"),
        (1000, "nom", "m", "tysiąc"),
        (2000, "gen", "m", "dwóch tysięcy"),
        (5004, "nom", "m", "pięć tysięcy cztery"),
        (1_000_000, "nom", "m", "milion"),
        (22_000_000, "nom", "m", "dwadzieścia dwa miliony"),
    ],
)
def test_cardinal(number: int, case: str, gender: str, words: str) -> None:
    assert cardinal(number, case, gender) == words


@pytest.mark.parametrize(
    ("number", "case", "gender", "words"),
    [
        (2, "gen", "f", "drugiej"),
        (3, "nom", "f", "trzecia"),
        (3, "nom", "n", "trzecie"),
        (23, "gen", "m", "dwudziestego trzeciego"),
        (100, "gen", "m", "setnego"),
        (1900, "gen", "m", "tysiąc dziewięćsetnego"),
        (2026, "loc", "m", "dwa tysiące dwudziestym szóstym"),
    ],
)
def test_ordinal(number: int, case: str, gender: str, words: str) -> None:
    assert ordinal(number, case, gender) == words
