# SPDX-License-Identifier: Apache-2.0
"""Wyzwalacz „Rozmowa”, dziennik rozmów i przejęcie rozmowy po padzie węzła. Uruchomienie jak w ``test_in_xbpm.py``."""

from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("modules.addons", reason="test działa tylko w środowisku XBPM")

from modules.addons.router import connect_triggers  # noqa: E402
from modules.engine.tests.test_engine import _agent, _end, _process, _task, agent_reply  # noqa: E402,F401

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_talk_in_xbpm import setup, start, turn  # noqa: E402

DONE = [
    {"say": "Zapisuję.", "fields": {"imie": "Jan Przykładowy", "termin": "2027-01-05"}, "end": "confirm"},
    {"say": "Do widzenia.", "fields": {}, "end": "done"},
]


async def until(check: Any, timeout: float = 20.0) -> Any:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if found := await check():
            return found
        await asyncio.sleep(0.1)
    raise AssertionError("nie doczekaliśmy się")


async def finish_talk(client: Any, fake: Any, base: str) -> str:
    session = (await start(client, base))["session"]
    fake.heard, fake.answers = ["Jan Przykładowy, piątego stycznia.", "Tak."], [dict(a) for a in DONE]
    await turn(client, base, session)
    assert (await turn(client, base, session))["ended"] == "done"
    return session


async def broken_talk(client: Any, fake: Any, base: str) -> None:
    session = (await start(client, base))["session"]
    fake.heard, fake.answers = ["Chcę się umówić."], [{"say": "Jak się nazywasz?", "fields": {}}]
    await turn(client, base, session)
    assert (await client.post(f"{base}/end", json={"session": session})).status_code == 204


async def test_conversation_starts_a_process_once(
    client: Any,
    container: Any,
    settings: Any,
    tmp_path: Path,
    agent_reply: Any,  # noqa: F811
) -> None:
    agent_reply(lambda _: "gotowe")
    fake, ident, token = await setup(client, settings, tmp_path)
    connect_triggers(client._transport.app.state)
    base = f"/api/public-x/talker/{token}"
    # rozmowa sprzed założenia usługi nie uruchamia niczego
    await finish_talk(client, fake, base)

    added = await client.post(
        "/api/x/talker/trigger-services",
        json={"name": "Po wizycie", "event_name": "rozmowa", "conversation_id": ident},
    )
    assert added.status_code == 201, added.text
    service = added.json()["id"]
    detail = (await client.get(f"/api/x/talker/trigger-services/{service}")).json()
    assert detail["conversation_name"] == "Umawianie wizyt" and detail["interrupted"] is False

    agent = await _agent(client, "Recepcja")
    pid = await _process(
        client,
        {
            "name": "Po rozmowie",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("s"), _end()],
            "edges": [{"id": "e1", "source": "s", "target": "end"}],
            "start": "s",
            "trigger": {"kind": "event", "event": "rozmowa"},
            "inputs": {"sections": [{"fields": [{"label": k, "required": False} for k in ("Imie", "Summary")]}]},
        },
    )
    await container.triggers.tick()

    async def events() -> list[dict[str, Any]]:
        return (await client.get(f"/api/trigger-services/{service}/events")).json()["items"]

    async def connected() -> bool:
        return (await client.get(f"/api/trigger-services/{service}")).json()["listener"]["state"] == "connected"

    await until(connected)
    await broken_talk(client, fake, base)  # przerwana: domyślnie bez procesu
    await finish_talk(client, fake, base)

    async def done() -> list[dict[str, Any]]:
        return [e for e in await events() if e["status"] == "done"]

    event = (await until(done))[0]
    payload = event["payload"]
    assert payload["imie"] == "Jan Przykładowy" and payload["completed"] is True and payload["end_reason"] == "done"
    assert "Imię: Jan Przykładowy" in payload["summary"] and "Gość: Jan Przykładowy" in payload["transcript"]

    talks = (await client.get(f"/api/x/talker/conversations/{ident}/talks")).json()
    assert talks["total"] == 3 and [t["completed"] for t in talks["items"]] == [True, False, True]
    entry = (await client.get(f"/api/x/talker/conversations/{ident}/talks/{talks['items'][0]['id']}")).json()
    assert len(entry["after"]) == 1 and entry["questions"] == 2
    assert [f["name"] for f in entry["fields"]] == ["Imię", "Termin"]
    run = (await client.get(f"/api/process-runs/{entry['after'][0]}")).json()
    assert run["process_id"] == pid

    # zmiana usługi: te same rozmowy nie idą drugi raz, przerwana (jeszcze nieprzyjęta) też nie wraca
    changed = await client.put(
        f"/api/x/talker/trigger-services/{service}",
        json={"name": "Po wizycie", "event_name": "rozmowa", "conversation_id": ident, "interrupted": True},
    )
    assert changed.status_code == 200, changed.text
    await container.triggers.tick()
    await until(connected)
    await broken_talk(client, fake, base)

    async def both() -> bool:
        return len(await done()) == 2

    await until(both)
    await asyncio.sleep(4)
    assert len(await events()) == 2
    newest = next(e for e in await events() if e["payload"]["completed"] is False)
    assert newest["payload"]["end_reason"] == "guest"

    assert (await client.delete(f"/api/x/talker/conversations/{ident}/talks/{entry['id']}")).status_code == 204
    assert (await client.get(f"/api/x/talker/conversations/{ident}/talks")).json()["total"] == 3


async def test_abandoned_and_old_talks(client: Any, settings: Any, tmp_path: Path) -> None:
    fake, ident, token = await setup(client, settings, tmp_path)
    base = f"/api/public-x/talker/{token}"
    await start(client, base)
    store = fake.router.store
    with store._db() as db:
        db.execute("UPDATE sessions SET started = started - 4000, seen = seen - 3000")
    talks = (await client.get(f"/api/x/talker/conversations/{ident}/talks")).json()
    assert talks["items"][0]["reason"] == "lost" and talks["items"][0]["seconds"] == 1000
    with store._db() as db:
        db.execute("UPDATE sessions SET started = started - 40 * 86400")
    assert (await client.get(f"/api/x/talker/conversations/{ident}/talks")).json()["total"] == 0


async def test_another_node_takes_over_an_unanswered_question(client: Any, settings: Any, tmp_path: Path) -> None:
    fake, ident, token = await setup(client, settings, tmp_path)
    base = f"/api/public-x/talker/{token}"
    session = (await start(client, base))["session"]
    fake.heard, fake.answers = ["Dzień dobry."], [{"say": "Słucham.", "fields": {}}]
    await turn(client, base, session)
    # węzeł zapisał, że pyta model, i padł przed odpowiedzią
    store = fake.router.store

    def died(data: dict[str, Any]) -> None:
        data["transcript"].pop()
        data["asked"], data["asked_at"] = data["seq"], time.time()
        data["answered"] = data["seq"] - 1

    store.update_session(session, died)
    assert (await client.post(f"{base}/reply", json={"session": session})).json()["reply"] is None

    def later(data: dict[str, Any]) -> None:
        data["asked_at"] -= 120

    store.update_session(session, later)
    fake.answers = [{"say": "Już odpowiadam.", "fields": {}}]
    again = (await client.post(f"{base}/reply", json={"session": session})).json()
    assert again["reply"]["sentences"] == ["Już odpowiadam."]


async def test_journal_is_only_for_those_who_edit(client: Any, settings: Any, tmp_path: Path) -> None:
    fake, ident, _ = await setup(client, settings, tmp_path)
    host = fake.router.talk.host
    host.can_edit = lambda _actor, _owner: False
    base = f"/api/x/talker/conversations/{ident}"
    assert (await client.get(f"{base}/talks")).status_code == 403
    assert (await client.get(f"{base}/talks/abc")).status_code == 403
    assert (await client.delete(f"{base}/talks/abc")).status_code == 403
    assert (await client.get("/api/x/talker/conversations?editable=true")).json()["total"] == 0
    body = {"name": "x", "event_name": "rozmowa", "conversation_id": ident}
    assert (await client.post("/api/x/talker/trigger-services", json=body)).status_code == 403
