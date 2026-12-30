# SPDX-License-Identifier: Apache-2.0
"""Rozmowa z gościem: strona publiczna (``/api/public-x/talker/<token>``) i ta sama dla zalogowanych
(``/api/x/talker/talk``, token w nagłówku, żeby nie trafiał do logów).

Tryb lokalny, na zmianę: przeglądarka wysyła nagraną wypowiedź (``hear``), prosi o odpowiedź (``reply``) i pobiera
nagrania kolejnych zdań (``speak``). Gość nie może kazać przeczytać własnego tekstu: ``speak`` czyta tylko zdania
zapisane w jego rozmowie. Stan jest w bazie dodatku, więc oba węzły XBPM widzą to samo, a nagrań nie zapisujemy.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
import secrets
import time
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.core.errors import DomainError
from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from talker_addon import director
from talker_addon.model import Settings
from talker_addon.sentences import sentences
from talker_addon.speech import DEFAULT_VOICE, MAX_HEAR_BYTES, Speech
from talker_addon.store import Store

log = logging.getLogger("abpm.talker")

MAX_TURNS = 80
#: ile nagrań przyjmiemy w jednej rozmowie (rozpoznawanie obciąża serwer)
MAX_RECORDINGS = 150
MAX_HEARD_TEXT = 1000
MAX_FAILURES = 3
DIRECTOR_TIMEOUT = 45.0
#: po zakończeniu można jeszcze przez chwilę pobrać nagranie pożegnania
GOODBYE_SECONDS = 180
WORKLET = Path(__file__).resolve().parents[2] / "web" / "worklet.js"


class StartIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consent: bool = False


class SessionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session: str = Field(min_length=20, max_length=100)


class SpeakIn(SessionIn):
    turn: int = Field(ge=0, le=1000)
    index: int = Field(ge=0, le=100)


class Talk:
    def __init__(self, host: Any, store: Store, speech: Speech) -> None:
        self.host = host
        self.store = store
        self.speech = speech
        self._audio: OrderedDict[tuple[str, ...], bytes] = OrderedDict()

    def settings(self) -> Settings:
        return Settings.model_validate(self.store.settings())

    def fail(self, message: str, status: int) -> DomainError:
        return self.host.error(message, status)

    def voice(self, conversation: dict[str, Any]) -> str:
        voice = conversation["voice"] or self.settings().voice
        if conversation["language"] != "pl" and voice.startswith("piper:"):
            return DEFAULT_VOICE
        return voice

    def limits(self, conversation: dict[str, Any]) -> dict[str, int]:
        own = conversation.get("limits") or {}
        return {k: own.get(k) or v for k, v in self.settings().limits.model_dump().items()}

    def problems(self, conversation: dict[str, Any]) -> list[str]:
        """Czego brakuje, żeby dało się rozmawiać: ``recognition`` albo ``voice``."""
        found = [] if self.speech.installed("parakeet") else ["recognition"]
        if not self.speech.ready(self.voice(conversation), self.settings().piper.model_dump()):
            found.append("voice")
        return found

    def conversation(self, token: str) -> dict[str, Any]:
        row = self.store.by_token(token)
        if row is None:
            raise self.fail("Nie ma takiej strony.", 404)
        return {"language": "pl", "access": "link", **row}

    def state(self, conversation: dict[str, Any], key: str, *, ended_ok: bool = False) -> dict[str, Any]:
        state = self.store.session(key, conversation["id"])
        if state is None:
            raise self.fail("Ta rozmowa już nie istnieje.", 410)
        if state["ended"] and not (ended_ok and time.time() - state["ended"] < GOODBYE_SECONDS):
            raise self.fail("Ta rozmowa się już skończyła.", 410)
        return state

    def update(self, key: str, change: Callable[[dict[str, Any]], Any]) -> tuple[dict[str, Any], Any]:
        try:
            return self.store.update_session(key, change)
        except LookupError:  # rozmowę usunięto w trakcie żądania
            raise self.fail("Ta rozmowa już nie istnieje.", 410) from None

    async def audit(self, action: str, conversation_id: str, data: dict[str, Any]) -> None:
        async with self.host.session() as s:
            self.host.record_audit(s, action, conversation_id, data)
            await s.commit()

    # ------------------------------------------------------------ strona

    def info(self, conversation: dict[str, Any]) -> dict[str, Any]:
        """Tylko to, co gość ma zobaczyć: bez celu, zakazów, stylu, wskazówek i procesów."""
        if conversation.get("locked"):  # niezalogowany przy rozmowie dla zalogowanych
            return {"access": "login", "language": conversation["language"]}
        page = conversation["page"]
        limits = self.limits(conversation)
        return {
            "access": conversation["access"],
            "language": conversation["language"],
            "title": page["title"] or conversation["name"],
            "intro": page["intro"],
            "accent": page["accent"],
            "fields": [{k: f[k] for k in ("key", "name", "type", "required")} for f in conversation["fields"]],
            "max_seconds": limits["max_minutes"] * 60,
            "keep_days": limits["keep_days"],
            "available": not self.problems(conversation),
        }

    # ------------------------------------------------------------ rozmowa

    def reply_of(self, state: dict[str, Any], turn: int) -> dict[str, Any]:
        return {
            "reply": {"turn": turn, "sentences": state["transcript"][turn]["sentences"]},
            "values": state["values"],
            "ended": state.get("reason", ""),
        }

    def say(self, state: dict[str, Any], text: str) -> int:
        parts = sentences(text)
        state["transcript"].append({"who": "agent", "text": text, "sentences": parts})
        return len(state["transcript"]) - 1

    async def start(self, conversation: dict[str, Any], address: str) -> dict[str, Any]:
        if self.problems(conversation):
            raise self.fail("Rozmowa jest chwilowo niedostępna.", 409)
        async with self.host.session() as s:
            if await self.host.principal(s, conversation["owner_id"]) is None:
                raise self.fail("Rozmowa jest chwilowo niedostępna.", 409)
        limits = self.limits(conversation)
        key = secrets.token_urlsafe(32)
        greeting = conversation["greeting"].strip() or director.phrase(conversation["language"], "greeting")
        state: dict[str, Any] = {"transcript": [], "values": {}, "seq": 0, "failures": 0, "spoken": 0, "reason": ""}
        turn = self.say(state, greeting)
        refused = self.store.start_session(
            key,
            conversation["id"],
            address,
            state,
            starts_per_hour=limits["starts_per_hour"],
            max_parallel=limits["max_parallel"],
            seconds_per_day=limits["minutes_per_day"] * 60,
            keep_days=limits["keep_days"],
        )
        if refused:
            raise self.fail("Teraz nie można rozpocząć rozmowy. Spróbuj później.", 429)
        await self.audit("guest_talk_start", conversation["id"], {"language": conversation["language"]})
        return {"session": key, "max_seconds": limits["max_minutes"] * 60, **self.reply_of(state, turn)}

    async def speak(self, conversation: dict[str, Any], body: SpeakIn) -> bytes:
        state = self.state(conversation, body.session, ended_ok=True)
        try:
            sentence = state["transcript"][body.turn]["sentences"][body.index]
        except (IndexError, KeyError):
            raise self.fail("Nie ma takiego zdania.", 404) from None

        def count(data: dict[str, Any]) -> bool:
            total = sum(len(t.get("sentences", [])) for t in data["transcript"])
            data["spoken"] += 1
            return data["spoken"] <= total * 3

        if not self.update(body.session, count)[1]:
            raise self.fail("Zbyt wiele powtórzeń.", 429)
        settings = self.settings()
        voice, speed = self.voice(conversation), conversation["speed"]
        cached = (voice, str(speed), settings.hour_style, conversation["language"], sentence)
        if (audio := self._audio.get(cached)) is None:
            _, audio = await self.speech.say(
                sentence,
                voice,
                speed=speed,
                hour_style=settings.hour_style,
                piper=settings.piper.model_dump(),
                language=conversation["language"],
            )
            self._audio[cached] = audio
            while len(self._audio) > 32:
                self._audio.popitem(last=False)
        return audio

    async def hear(self, conversation: dict[str, Any], key: str, audio: bytes, heard: str) -> dict[str, Any]:
        """``heard``: „tura:zdanie”, gdy gość przerwał agentowi. Reszty wypowiedzi nie słyszał."""
        self.state(conversation, key)

        def record(data: dict[str, Any]) -> bool:
            data["recordings"] = data.get("recordings", 0) + 1
            return data["recordings"] <= MAX_RECORDINGS and len(data["transcript"]) < MAX_TURNS * 2

        if not self.update(key, record)[1]:
            raise self.fail("Rozmowa jest za długa.", 429)
        text = (await self.speech.hear(audio, conversation["language"]))[:MAX_HEARD_TEXT]

        def add(data: dict[str, Any]) -> None:
            transcript = data["transcript"]
            turn, _, index = heard.partition(":")
            if turn.isdigit() and index.removeprefix("-").isdigit() and 0 < int(turn) < len(transcript):
                spoken, count = transcript[int(turn)], int(index) + 1
                if spoken["who"] == "agent" and count <= 0 and int(turn) == len(transcript) - 1:
                    transcript.pop()  # odpowiedź przyszła, gdy gość jeszcze mówił: nie usłyszał ani słowa
                elif spoken["who"] == "agent" and 0 < count < len(spoken["sentences"]):
                    spoken["text"] = " ".join(spoken["sentences"][:count]) + " …"
            if not text:
                return
            if transcript[-1]["who"] == "guest":
                transcript[-1]["text"] = f"{transcript[-1]['text']} {text}"[: MAX_HEARD_TEXT * 2]
            else:
                transcript.append({"who": "guest", "text": text})
            data["seq"] += 1

        self.update(key, add)
        return {"heard": text}

    async def reply(self, conversation: dict[str, Any], key: str) -> dict[str, Any]:
        state = self.state(conversation, key)
        language = conversation["language"]
        transcript = state["transcript"]
        out_of_time = time.time() - state["started"] >= self.limits(conversation)["max_minutes"] * 60
        answer: dict[str, Any] | None = None
        final = ""
        nothing = {"reply": None, "values": state["values"], "ended": ""}

        def claim(data: dict[str, Any]) -> bool:
            """Na jedną wypowiedź gościa model pytamy raz, także gdy przyjdzie wiele żądań naraz."""
            if data.get("asked") == data["seq"]:
                return False
            data["asked"] = data["seq"]
            return True

        if out_of_time or len(transcript) >= MAX_TURNS * 2 - 1:
            final = "time"
        elif transcript[-1]["who"] != "guest" or not self.update(key, claim)[1]:
            return nothing
        else:
            chosen = self.settings().director
            try:
                raw = await asyncio.wait_for(
                    self.host.ask_ai(
                        director.prompt(conversation, transcript, state["values"], dt.date.today()),
                        system=director.system_prompt(conversation),
                        runtime=chosen.runtime,
                        model=chosen.model,
                        owner_id=conversation["owner_id"],
                        timeout=DIRECTOR_TIMEOUT,
                    ),
                    DIRECTOR_TIMEOUT + 15,
                )
                answer = director.parse(raw, conversation)
            except (DomainError, TimeoutError):
                log.warning("Reżyser rozmowy nie odpowiedział", exc_info=True)

        def add(data: dict[str, Any]) -> int | None:
            if data["seq"] != state["seq"]:
                return None  # gość dopowiedział coś w trakcie: ta odpowiedź jest nieaktualna
            if final:
                data["reason"] = final
                return self.say(data, director.phrase(language, final))
            if answer is None:
                data["failures"] += 1
                if data["failures"] >= MAX_FAILURES:
                    data["reason"] = "error"
                    return self.say(data, director.phrase(language, "failed"))
                return self.say(data, director.phrase(language, "again"))
            data["failures"] = 0
            data["values"].update(answer["fields"])
            if answer["end"] == "bye" or (answer["end"] == "done" and director.complete(conversation, data["values"])):
                data["reason"] = answer["end"]
            return self.say(data, answer["say"])

        state, turn = self.update(key, add)
        if turn is None:
            return {"reply": None, "values": state["values"], "ended": ""}
        if state["reason"]:
            await self.audit("guest_talk_end", conversation["id"], {"reason": state["reason"]})
        return self.reply_of(state, turn)

    async def end(self, conversation: dict[str, Any], key: str) -> None:
        state = self.store.session(key, conversation["id"])
        if state is None or state["ended"]:
            return
        self.update(key, lambda data: data.update(reason="guest"))
        await self.audit("guest_talk_end", conversation["id"], {"reason": "guest"})


def _routes(router: APIRouter, talk: Talk, prefix: str, conversation_of: Callable[..., Any]) -> None:
    found = Depends(conversation_of)

    @router.get(prefix or "")
    async def info(conversation: dict[str, Any] = found) -> dict[str, Any]:
        return talk.info(conversation)

    @router.post(f"{prefix}/start")
    async def start(body: StartIn, request: Request, conversation: dict[str, Any] = found) -> dict[str, Any]:
        if not body.consent:
            raise talk.fail("Rozmowa wymaga zgody.", 422)
        return await talk.start(conversation, request.client.host if request.client else "")

    @router.post(f"{prefix}/speak")
    async def speak(body: SpeakIn, conversation: dict[str, Any] = found) -> Response:
        return Response(await talk.speak(conversation, body), media_type="audio/wav")

    @router.post(f"{prefix}/hear")
    async def hear(
        request: Request,
        x_talk_session: str = Header("", max_length=100),
        x_talk_heard: str = Header("", max_length=12),
        conversation: dict[str, Any] = found,
    ) -> dict[str, Any]:
        talk.state(conversation, x_talk_session)  # zanim przyjmiemy nagranie
        audio = bytearray()
        async for chunk in request.stream():
            audio += chunk
            if len(audio) > MAX_HEAR_BYTES:
                raise talk.fail("Wypowiedź jest za długa.", 413)
        return await talk.hear(conversation, x_talk_session, bytes(audio), x_talk_heard)

    @router.post(f"{prefix}/reply")
    async def reply(body: SessionIn, conversation: dict[str, Any] = found) -> dict[str, Any]:
        return await talk.reply(conversation, body.session)

    @router.post(f"{prefix}/end", status_code=204)
    async def end(body: SessionIn, conversation: dict[str, Any] = found) -> None:
        await talk.end(conversation, body.session)


def public_router(talk: Talk) -> APIRouter:
    """Trasy bez logowania. Rozmowa „tylko dla zalogowanych” mówi stronie, że trzeba się zalogować."""
    router = APIRouter()

    async def anyone(token: str, request: Request) -> dict[str, Any]:
        conversation = talk.conversation(token)
        if conversation["access"] != "link":
            if request.method == "GET":
                return {**conversation, "locked": True}
            raise talk.fail("Ta rozmowa wymaga zalogowania.", 401)
        return conversation

    @router.get("/{token}/worklet")  # bez kropki: most przepuszcza tylko takie człony adresu
    async def worklet(token: str) -> Response:
        talk.conversation(token)
        return FileResponse(WORKLET, media_type="text/javascript")

    _routes(router, talk, "/{token}", anyone)
    return router


def private_routes(router: APIRouter, talk: Talk) -> None:
    """Te same trasy dla zalogowanych, pod ``/api/x/talker/talk``."""
    user = Depends(talk.host.current_user)

    async def logged(x_talk_token: str = Header("", max_length=200), _: Any = user) -> dict[str, Any]:
        return talk.conversation(x_talk_token)

    _routes(router, talk, "/talk", logged)
