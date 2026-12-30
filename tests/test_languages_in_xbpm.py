# SPDX-License-Identifier: Apache-2.0
"""Teksty autora w języku gościa: ikona tłumaczeń przy polach, strona, głos, reżyser i zebrane dane.

Uruchomienie jak w ``test_in_xbpm.py`` (z katalogu ``backend`` XBPM, po ``npm run pack``).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("modules.addons", reason="test działa tylko w środowisku XBPM")

from talker_addon.languages import localized, option_key  # noqa: E402
from test_talk_in_xbpm import CONVERSATION, setup, start, turn  # noqa: E402

EN = {"Accept-Language": "en-GB,en;q=0.9"}
FIELDS = [
    *CONVERSATION["fields"],
    {"name": "Pora", "type": "choice", "options": ["Rano", "Po południu"], "required": True},
]


async def translate(client: Any, ident: str, texts: dict[str, str], locale: str = "en") -> None:
    for key, value in texts.items():
        ref = f"x.talker:{ident}:{key}"
        saved = await client.put(f"/api/translations/fields/{locale}?ref={ref}", json={"value": value})
        assert saved.status_code == 204, saved.text


async def saved(client: Any, ident: str, key: str) -> dict[str, str]:
    found = await client.get(f"/api/translations/fields?ref=x.talker:{ident}:{key}")
    result: dict[str, str] = found.json()
    return result


async def test_guest_gets_translations_and_data_stays(client: Any, settings: Any, tmp_path: Path) -> None:
    fake, ident, token = await setup(client, settings, tmp_path, fields=FIELDS)
    view = (await client.get(f"/api/x/talker/conversations/{ident}")).json()
    morning = view["option_keys"]["pora"]["Rano"]
    await translate(
        client,
        ident,
        {
            "title": "Appointment",
            "greeting": "Hello, we have a slot at 9:30. What is your name?",
            "goal": "Book a visit at the surgery.",
            "f:imie:name": "Your name",
            "f:pora:name": "Time of day",
            f"f:pora:o:{morning}": "Morning",
        },
    )
    base = f"/api/public-x/talker/{token}"
    info = (await client.get(base, headers=EN)).json()
    assert info["language"] == "en" and info["title"] == "Appointment"
    assert info["intro"] == "Umówimy termin."  # bez tłumaczenia zostaje tekst autora
    assert [f["name"] for f in info["fields"]] == ["Your name", "Termin", "Uwagi", "Time of day"]
    assert info["fields"][3]["labels"] == {"Rano": "Morning", "Po południu": "Po południu"}
    polish = (await client.get(base)).json()
    assert polish["title"] == "Wizyta" and "labels" not in polish["fields"][3]

    started = await start(client, base, headers=EN)
    session = started["session"]
    assert started["reply"]["sentences"] == ["Hello, we have a slot at 9:30.", "What is your name?"]
    await client.post(f"{base}/speak", json={"session": session, "turn": 0, "index": 0}, headers=EN)
    assert fake.said[-1][1] == "en" and "nine thirty" in fake.said[-1][0]

    fake.heard.append("Tom, in the morning, 2027-01-05")
    values = {"imie": "Tom", "termin": "2027-01-05", "pora": "Morning"}
    fake.answers.append({"say": "Thank you.", "fields": values, "end": "confirm"})
    reply = await turn(client, base, session, "")
    # zapisana jest opcja autora, a czytana nazwa w języku gościa
    assert reply["values"] == {"imie": "Tom", "termin": "2027-01-05", "pora": "Rano"}
    assert "Your name: Tom." in reply["reply"]["sentences"]
    assert "Time of day: Morning." in reply["reply"]["sentences"]
    system, prompt = fake.prompts[-1]
    data = json.loads(prompt)
    assert "English" in system and data["goal"] == "Book a visit at the surgery."
    assert data["do_not_say"] == "Nie obiecuj terminów."
    assert data["wanted_fields"][3]["options"] == ["Morning", "Po południu"]

    fake.heard.append("yes")
    fake.answers.append({"say": "Goodbye.", "fields": {}, "end": "done"})
    reply = await turn(client, base, session)
    assert reply["ended"] == "done" and reply["values"]["pora"] == "Rano"
    assert json.loads(fake.prompts[-1][1])["collected"]["pora"] == "Morning"


async def test_untranslated_greeting_is_read_in_the_author_language(client: Any, settings: Any, tmp_path: Path) -> None:
    fake, _, token = await setup(client, settings, tmp_path)
    base = f"/api/public-x/talker/{token}"
    started = await start(client, base, headers=EN)
    assert started["reply"]["sentences"][-1] == "Jak się nazywasz?"
    await client.post(f"{base}/speak", json={"session": started["session"], "turn": 0, "index": 0}, headers=EN)
    assert fake.said[-1][1] == "pl" and "dziewiątej trzydzieści" in fake.said[-1][0]


async def test_translations_go_with_their_field_and_conversation(client: Any, settings: Any, tmp_path: Path) -> None:
    _, ident, _ = await setup(client, settings, tmp_path, fields=FIELDS)
    morning = f"f:pora:o:{option_key('Rano')}"
    await translate(client, ident, {"greeting": "Hello", "f:pora:name": "Time", morning: "Morning"})
    row = (await client.get(f"/api/x/talker/conversations/{ident}")).json()
    fields = [f for f in row["fields"] if f["key"] != "pora"]
    changed = await client.put(f"/api/x/talker/conversations/{ident}", json={**CONVERSATION, "fields": fields})
    assert changed.status_code == 200, changed.text
    assert await saved(client, ident, "f:pora:name") == {} and await saved(client, ident, morning) == {}
    assert await saved(client, ident, "greeting") == {"en": "Hello"}
    assert (await client.delete(f"/api/x/talker/conversations/{ident}")).status_code == 204
    missing = await client.get(f"/api/translations/fields?ref=x.talker:{ident}:greeting")
    assert missing.status_code == 403  # nie ma już właściciela ani tekstów


def test_two_options_with_one_name_keep_the_author_names() -> None:
    conversation = {
        "name": "n",
        "goal": "",
        "forbidden": "",
        "greeting": "",
        "style": "",
        "page": {"title": "", "intro": ""},
        "fields": [{"key": "a", "name": "A", "hint": "", "options": ["Tak", "Nie"]}],
    }
    same = {f"f:a:o:{option_key(o)}": "Yes" for o in ("Tak", "Nie")}
    assert localized(conversation, same)["fields"][0]["labels"] == {"Tak": "Tak", "Nie": "Nie"}
    assert localized(conversation, {"greeting": "Hi"})["greeting"] == ""  # pusty tekst autora zostaje pusty
