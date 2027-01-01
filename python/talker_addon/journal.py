# SPDX-License-Identifier: Apache-2.0
"""Po rozmowie: wyzwalacz „Rozmowa” (proces dostaje to, co ustalono) i dziennik rozmów dla autora.

Wszystko pochodzi od gościa, więc XBPM traktuje zdarzenie jak dane spoza firmy. Jedna rozmowa to jedno zdarzenie
(stały klucz ``_dedupe``), także po restarcie i przy dwóch węzłach. Transkrypcję widzi i kasuje tylko ten, kto może
zmieniać rozmowę.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import time
import uuid
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from talker_addon import director
from talker_addon.store import Store
from talker_addon.talk import Talk

#: nazwa zdarzenia, którą formularz usługi wyzwalającej proponuje
EVENT = "rozmowa"
#: co ile sekund szukamy zakończonych rozmów
POLL_SECONDS = 3.0
SPEAKERS = {"pl": {"agent": "Agent", "guest": "Gość"}, "en": {"agent": "Agent", "guest": "Guest"}}


class TriggerIn(BaseModel):
    """To, co wysyła formularz usługi wyzwalającej XBPM (nazwę i zdarzenie dokłada platforma)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100)
    event_name: str = Field(min_length=1, max_length=100)
    conversation_id: str = Field(min_length=1, max_length=64)
    #: także rozmowy przerwane przed potwierdzeniem ustaleń
    interrupted: bool = False


def _spoke(talk: dict[str, Any]) -> bool:
    return any(t["who"] == "guest" for t in talk["transcript"])


def reason_of(talk: dict[str, Any]) -> str:
    """Powód końca: pusty, gdy rozmowa trwa, ``lost``, gdy urwała się bez powodu."""
    if talk.get("reason"):
        return str(talk["reason"])
    return "lost" if talk["ended"] else ""


def completed(conversation: dict[str, Any], talk: dict[str, Any]) -> bool:
    """Z polami: tylko po potwierdzeniu ustaleń. Bez pól: każde zwykłe zakończenie."""
    reason = reason_of(talk)
    return reason == "done" or (not conversation["fields"] and reason in ("bye", "guest"))


def seconds_of(talk: dict[str, Any]) -> int:
    return int(max(0, (talk["ended"] or talk["seen"]) - talk["started"]))


def values_of(conversation: dict[str, Any], values: dict[str, Any]) -> list[dict[str, Any]]:
    """Zebrane wartości z nazwami pól, w kolejności z edytora. Pole usunięte z rozmowy zostaje pod kluczem."""
    names = {f["key"]: f["name"] for f in conversation["fields"]}
    order = [k for k in names if k in values] + [k for k in values if k not in names]
    return [{"key": k, "name": names.get(k, k), "value": values[k]} for k in order]


def event(conversation: dict[str, Any], talk: dict[str, Any]) -> dict[str, Any]:
    """Ładunek zdarzenia. Wartości pól są też na wierzchu, żeby wypełniały parametry procesu o tych kluczach."""
    language = talk.get("language") or conversation["language"]
    values = talk["values"]
    speakers = SPEAKERS.get(language, SPEAKERS["pl"])
    summary = "\n".join(
        f"{v['name']}: "
        f"{director.phrase(language, 'yes' if v['value'] else 'no') if isinstance(v['value'], bool) else v['value']}"
        for v in values_of(conversation, values)
    )
    return {
        **values,
        "conversation": conversation["name"],
        "talk_id": talk["id"][:16],
        "completed": completed(conversation, talk),
        "end_reason": reason_of(talk),
        "language": language,
        "started": dt.datetime.fromtimestamp(talk["started"], dt.UTC).isoformat(timespec="seconds"),
        "seconds": seconds_of(talk),
        "guest_email": talk.get("guest_email", ""),
        "summary": summary,
        "fields": values,
        # na końcu: przy bardzo długiej rozmowie XBPM skraca treść od dołu
        "transcript": "\n".join(f"{speakers[t['who']]}: {t['text']}" for t in talk["transcript"]),
    }


def sample(conversation: dict[str, Any]) -> dict[str, Any]:
    """Przykład, z którego XBPM projektuje parametry procesu."""
    example = {"number": "2", "amount": "150 zł", "date": "2027-01-05", "time": "09:30", "boolean": True}
    example |= {"phone": "+48 600 000 000", "email": "gosc@example.com"}
    values = {
        f["key"]: f["options"][0] if f["type"] == "choice" else example.get(f["type"], "tekst")
        for f in conversation["fields"]
    }
    now = time.time()
    talk = {
        "id": "0" * 64,
        "values": values,
        "reason": "done",
        "started": now - 90,
        "seen": now,
        "ended": now,
        "guest_email": "",
        "language": conversation["language"],
        "transcript": [{"who": "agent", "text": "Dzień dobry."}, {"who": "guest", "text": "Dzień dobry."}],
    }
    return event(conversation, talk)


class Journal:
    def __init__(self, host: Any, store: Store, talk: Talk) -> None:
        self.host = host
        self.store = store
        self.talking = talk

    def conversation(self, ident: str) -> dict[str, Any]:
        row = self.store.conversation(ident)
        if row is None:
            raise self.host.error("Nie ma takiej rozmowy albo nie masz do niej dostępu.", 404)
        return {"language": "pl", **row}

    def editable(self, actor: Any, ident: str) -> dict[str, Any]:
        """Transkrypcje to dane gości: tylko dla tych, którzy mogą zmieniać rozmowę."""
        row = self.conversation(ident)
        if not self.host.can_edit(actor, row["owner_id"]):
            raise self.host.error("Rozmowy gości widzi właściciel rozmowy albo administrator.", 403)
        return row

    def tidy(self, conversation: dict[str, Any]) -> None:
        self.store.tidy(conversation["id"], self.talking.limits(conversation)["keep_days"])

    # ------------------------------------------------------------ zdarzenia

    async def listener(self, source: dict[str, Any]) -> dict[str, Any]:
        """Rozmowa usługi, o ile ten, kto ją założył, nadal może czytać jej transkrypcje."""
        row = self.store.conversation(source["conversation_id"])
        if row is None:
            raise self.host.error("Rozmowa tej usługi została usunięta.")
        async with self.host.session() as s:
            actor = await self.host.principal(s, source["by"])
        if actor is None or not self.host.can_edit(actor, row["owner_id"]):
            raise self.host.error("Osoba, która założyła usługę, nie ma już dostępu do tej rozmowy.")
        return {"language": "pl", **row}

    async def stream(self, source: dict[str, Any]) -> AsyncIterator[dict[str, Any] | None]:
        conversation = await self.listener(source)
        down = await self.talking.outage(conversation)
        yield self.state_of(down)
        while True:
            conversation = await self.listener(source)
            self.tidy(conversation)
            for talk in self.store.undelivered(source["id"], conversation["id"], source["since"]):
                if _spoke(talk) and (source["interrupted"] or completed(conversation, talk)):
                    yield {**event(conversation, talk), "_dedupe": talk["id"]}
                # tu jesteśmy dopiero, gdy XBPM zapisał zdarzenie: po restarcie nic nie ginie
                self.store.mark_delivered(source["id"], talk["id"])
            # po przekazaniu zakończonych: awaria serwera mowy nie zatrzymuje tego, co już ustalono
            shown, down = down, await self.talking.outage(conversation)
            if down != shown:
                yield self.state_of(down)
            await asyncio.sleep(POLL_SECONDS)

    @staticmethod
    def state_of(down: str) -> dict[str, Any] | None:
        """Dla XBPM: ``None`` to działająca usługa, ``_waiting`` to usługa, która czeka, z powodem."""
        return {"_waiting": f"Rozmowy są niedostępne. {down}"} if down else None

    async def services(self, s: AsyncSession, conversation_id: str) -> list[dict[str, Any]]:
        return [t for t in await self.host.triggers(s) if t["config"]["source"]["conversation_id"] == conversation_id]

    async def save_trigger(self, s: AsyncSession, actor: Any, trigger_id: str | None, body: TriggerIn) -> str:
        conversation = self.editable(actor, body.conversation_id)
        host = self.host
        source = {"id": uuid.uuid4().hex, "since": time.time()}
        if trigger_id:
            old = next((t for t in await host.triggers(s) if t["id"] == trigger_id), None)
            if old is None:
                raise host.error("Nie ma takiej usługi.", 404)
            before = old["config"]["source"]
            if before["conversation_id"] == conversation["id"]:
                source = {"id": before["id"], "since": before["since"]}  # nic nie ginie i nic nie wraca
        saved = await host.save_trigger(
            s,
            actor,
            trigger_id=trigger_id,
            name=body.name,
            event_name=body.event_name,
            source={
                **source,
                "conversation_id": conversation["id"],
                "interrupted": body.interrupted,
                "by": actor.user_id,
            },
            label=conversation["name"],
            path=conversation["id"],
            sample=sample(conversation),
        )
        host.record_audit(s, "trigger_save", saved, {"conversation": conversation["name"]}, actor_id=actor.user_id)
        return str(saved)

    # ------------------------------------------------------------ dziennik

    def line(self, conversation: dict[str, Any], talk: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": talk["id"],
            "started": talk["started"],
            "seconds": seconds_of(talk),
            "reason": reason_of(talk),
            "completed": completed(conversation, talk),
            "language": talk.get("language") or conversation["language"],
            "guest_email": talk.get("guest_email", ""),
            "values": len(talk["values"]),
        }

    async def detail(self, s: AsyncSession, conversation: dict[str, Any], talk: dict[str, Any]) -> dict[str, Any]:
        after: list[str] = []
        if hasattr(self.host, "trigger_runs"):
            for service in await self.services(s, conversation["id"]):
                after += await self.host.trigger_runs(s, service["id"], talk["id"])
        return {
            **self.line(conversation, talk),
            "questions": talk.get("questions", 0),
            "transcript": [{"who": t["who"], "text": t["text"]} for t in talk["transcript"]],
            "fields": values_of(conversation, talk["values"]),
            "used": talk.get("used", []),
            "after": after,
        }


def routes(router: APIRouter, journal: Journal) -> None:
    host = journal.host
    session = Depends(host.db_session)
    viewer = Depends(host.require("talker.view"))
    author = Depends(host.require("talker.manage"))
    manage = Depends(host.require("trigger.manage"))

    @router.get("/conversations/{ident}/talks")
    async def talks(
        ident: str, limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0), actor: Any = viewer
    ) -> dict[str, Any]:
        conversation = journal.editable(actor, ident)
        journal.tidy(conversation)
        found, total = journal.store.talks(ident, limit, offset)
        return {
            "name": conversation["name"],
            "keep_days": journal.talking.limits(conversation)["keep_days"],
            "items": [journal.line(conversation, t) for t in found],
            "total": total,
        }

    @router.get("/conversations/{ident}/talks/{talk_id}")
    async def talk_detail(ident: str, talk_id: str, actor: Any = viewer, s: AsyncSession = session) -> dict[str, Any]:
        conversation = journal.editable(actor, ident)
        found = journal.store.talk(ident, talk_id)
        if found is None:
            raise host.error("Nie ma takiego wpisu w dzienniku.", 404)
        return {"name": conversation["name"], **await journal.detail(s, conversation, found)}

    @router.delete("/conversations/{ident}/talks/{talk_id}", status_code=204)
    async def talk_delete(ident: str, talk_id: str, actor: Any = author, s: AsyncSession = session) -> None:
        journal.editable(actor, ident)
        if not journal.store.delete_talk(ident, talk_id):
            raise host.error("Nie ma takiego wpisu w dzienniku.", 404)
        host.record_audit(s, "talk_delete", ident, {"talk": talk_id[:16]}, actor_id=actor.user_id)
        await s.commit()

    @router.get("/trigger-services/{trigger_id}")
    async def trigger_detail(trigger_id: str, actor: Any = manage, s: AsyncSession = session) -> dict[str, Any]:
        found = next((t for t in await host.triggers(s) if t["id"] == trigger_id), None)
        if found is None:
            raise host.error("Nie ma takiej usługi.", 404)
        source = found["config"]["source"]
        conversation = journal.editable(actor, source["conversation_id"])
        return {
            "conversation_id": conversation["id"],
            "conversation_name": conversation["name"],
            "interrupted": source["interrupted"],
        }

    @router.post("/trigger-services", status_code=201)
    async def trigger_add(body: TriggerIn, actor: Any = manage, s: AsyncSession = session) -> dict[str, str]:
        saved = await journal.save_trigger(s, actor, None, body)
        await s.commit()
        return {"id": saved}

    @router.put("/trigger-services/{trigger_id}")
    async def trigger_change(
        trigger_id: str, body: TriggerIn, actor: Any = manage, s: AsyncSession = session
    ) -> dict[str, str]:
        saved = await journal.save_trigger(s, actor, trigger_id, body)
        await s.commit()
        return {"id": saved}

    router.trigger_stream = journal.stream  # type: ignore[attr-defined]
