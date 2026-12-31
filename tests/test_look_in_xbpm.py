# SPDX-License-Identifier: Apache-2.0
"""Wygląd strony rozmowy i rozmowa jako klocek strony XBPM."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from test_talk_in_xbpm import CONVERSATION, setup, start

URL = "/api/x/talker/conversations"
PIXEL = "data:image/png;base64,iVBORw0KGgo="


async def test_look_is_checked_and_reaches_the_guest(client: Any, settings: Any, tmp_path: Path) -> None:
    _, ident, token = await setup(client, settings, tmp_path)
    base = f"/api/public-x/talker/{token}"
    look = (await client.get(base)).json()["look"]  # rozmowa sprzed tych ustawień dostaje domyślne
    assert look["icon"] == "mic" and "accent" not in look and "theme" not in look

    page = {
        **CONVERSATION["page"],
        **{"icon": "phone", "image": PIXEL},
        **{
            "consent": "Zgadzam się",
            "button": "pill",
            "start_label": "Zadzwoń",
            "order": ["talk", "title"],
            "hidden": ["fields"],
        },
    }
    saved = await client.put(f"{URL}/{ident}", json={**CONVERSATION, "page": page})
    assert saved.status_code == 200, saved.text
    look = (await client.get(base)).json()["look"]
    assert look["order"] == ["talk", "title", "intro", "captions", "fields"]  # brakujące dochodzą na końcu
    assert (look["icon"], look["image"], look["start_label"]) == ("phone", PIXEL, "Zadzwoń")

    assert (look["consent"], look["notice"]) == ("Zgadzam się", "")

    for wrong in (
        {"accent": "#8b5cf6"},  # kolory daje motyw XBPM
        {"image": "https://example.com/a.png"},
        {"image": "data:image/svg+xml;base64,PHN2Zz4="},
        {"icon": "nieznana"},
        {"hidden": ["talk"]},  # zgody i przycisku nie da się ukryć
    ):
        bad = await client.put(f"{URL}/{ident}", json={**CONVERSATION, "page": {**page, **wrong}})
        assert bad.status_code == 422, wrong


async def test_sections_of_the_findings(client: Any, settings: Any, tmp_path: Path) -> None:
    _, ident, token = await setup(client, settings, tmp_path)
    fields = [{"name": "Imię"}, {"name": "Termin", "type": "date"}]
    sections = [{"title": "Kto", "columns": 1, "fields": ["#0", "brak", "#0"]}, {"title": "Kiedy", "fields": ["#1"]}]
    body = {**CONVERSATION, "fields": fields, "page": {**CONVERSATION["page"], "sections": sections}}
    saved = await client.put(f"{URL}/{ident}", json=body)
    assert saved.status_code == 200, saved.text
    assert [s["fields"] for s in saved.json()["page"]["sections"]] == [["imie"], ["termin"]]
    assert set(saved.json()["section_keys"]) == {"Kto", "Kiedy"}
    look = (await client.get(f"/api/public-x/talker/{token}")).json()["look"]
    assert [(s["title"], s["columns"]) for s in look["sections"]] == [("Kto", 1), ("Kiedy", 2)]

    end = {"hidden": ["title", "captions"], "intro": "Dziękujemy.", "sections": [{"title": "Wynik", "fields": ["#1"]}]}
    body["page"] = {**body["page"], "screens": {"end": end}, "farewell": "Do widzenia."}
    saved = await client.put(f"{URL}/{ident}", json=body)
    assert saved.status_code == 200, saved.text
    assert set(saved.json()["section_keys"]) == {"Kto", "Kiedy", "Wynik"}
    look = (await client.get(f"/api/public-x/talker/{token}")).json()["look"]
    assert look["screens"]["end"]["sections"][0]["fields"] == ["termin"] and look["farewell"] == "Do widzenia."


async def test_old_record_and_access_from_the_trigger(client: Any, settings: Any, tmp_path: Path) -> None:
    _, ident, token = await setup(client, settings, tmp_path)
    store = client._transport.app.state.addons.load("talker").router.store
    old = store.conversation(ident)
    for gone in ("id", "owner_id", "visibility", "updated"):
        del old[gone]
    old.update(lookup_timeout=90, lookup_fallback="Oddzwonimy.", processes=[{"id": "p1", "name": "Terminy"}])
    old["page"].update(accent="rose", theme="dark", background="glow")
    store.save(ident, old)
    read = store.conversation(ident)
    assert read["processes"] == [{"id": "p1", "name": "Terminy", "timeout": 90, "fallback": "Oddzwonimy."}]
    assert "lookup_timeout" not in read and "accent" not in read["page"]

    changed = await client.put(f"{URL}/{ident}/access", json={"access": "login", "external": True})
    assert changed.status_code == 200, changed.text
    assert (changed.json()["access"], changed.json()["external"], changed.json()["name"]) == (
        "login",
        False,
        old["name"],
    )
    assert (await client.get(f"/api/public-x/talker/{token}")).json()["access"] == "login"
    assert (await client.put(f"{URL}/{ident}/access", json={"access": "kazdy"})).status_code == 422


async def test_conversation_on_an_xbpm_page(client: Any, settings: Any, tmp_path: Path) -> None:
    _, ident, token = await setup(client, settings, tmp_path)
    # klocek działa niezależnie od linku rozmowy
    assert (await client.delete(f"{URL}/{ident}/link")).status_code == 204
    assert (await client.get(f"/api/public-x/talker/{token}")).status_code == 404

    choices = (await client.get("/api/pages/addon-blocks/talker/conversation/choices?q=wizyt")).json()
    assert choices == {"items": [{"id": ident, "name": "Umawianie wizyt"}], "total": 1}
    block = {"id": "rozmowa", "type": "addon", "addon_id": "talker", "block": "conversation", "item_id": ident}
    made = await client.post("/api/pages", json={"name": "Kontakt", "components": [block]})
    assert made.status_code == 201, made.text
    page = made.json()["id"]

    opened = (await client.get(f"/api/pages/{page}/components/rozmowa/block")).json()
    again = (await client.get(f"/api/pages/{page}/components/rozmowa/block")).json()
    assert opened["token"] != again["token"]
    base = f"/api/public-x/talker/{opened['token']}"
    assert (await client.get(base)).json()["title"] == "Wizyta"
    assert (await start(client, base))["session"]

    assert (await client.get(f"{URL}/{ident}")).json()["pages"] == [{"id": page, "name": "Kontakt"}]
    assert (await client.delete(f"{URL}/{ident}")).status_code == 409
    assert (await client.delete(f"/api/pages/{page}")).status_code in (200, 204)
    assert (await client.delete(f"{URL}/{ident}")).status_code == 204
    assert (await client.get(base)).status_code == 404


async def test_page_ticket_expires(client: Any, settings: Any, tmp_path: Path) -> None:
    _, ident, _ = await setup(client, settings, tmp_path)
    store = client._transport.app.state.addons.load("talker").router.store
    store.add_ticket(ident, "k" * 32)
    assert store.by_token("k" * 32)["id"] == ident
    with store._db() as db:
        db.execute("UPDATE tickets SET expires = 1")
    assert store.by_token("k" * 32) is None
