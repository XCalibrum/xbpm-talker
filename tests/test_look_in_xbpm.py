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
    assert look["accent"] == "green" and look["icon"] == "mic" and look["theme"] == "auto"

    page = {
        **CONVERSATION["page"],
        **{"accent": "#8b5cf6", "theme": "dark", "background": "glow", "icon": "phone", "image": PIXEL},
        **{"button": "pill", "start_label": "Zadzwoń", "order": ["talk", "title"], "hidden": ["fields"]},
    }
    saved = await client.put(f"{URL}/{ident}", json={**CONVERSATION, "page": page})
    assert saved.status_code == 200, saved.text
    look = (await client.get(base)).json()["look"]
    assert look["order"] == ["talk", "title", "intro", "captions", "fields"]  # brakujące dochodzą na końcu
    assert (look["accent"], look["image"], look["start_label"]) == ("#8b5cf6", PIXEL, "Zadzwoń")

    for wrong in (
        {"accent": "red;}"},
        {"image": "https://example.com/a.png"},
        {"image": "data:image/svg+xml;base64,PHN2Zz4="},
        {"icon": "nieznana"},
        {"hidden": ["talk"]},  # zgody i przycisku nie da się ukryć
    ):
        bad = await client.put(f"{URL}/{ident}", json={**CONVERSATION, "page": {**page, **wrong}})
        assert bad.status_code == 422, wrong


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
