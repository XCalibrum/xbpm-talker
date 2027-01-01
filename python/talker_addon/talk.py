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

from talker_addon import director, guard, languages
from talker_addon import lookup as lookups
from talker_addon.model import Page, Settings
from talker_addon.sentences import sentences
from talker_addon.speech import DEFAULT_VOICE, FEMALE_VOICES, MAX_HEAR_BYTES, Speech
from talker_addon.store import Store

log = logging.getLogger("abpm.talker")

MAX_TURNS = 80
#: ile nagrań przyjmiemy w jednej rozmowie (rozpoznawanie obciąża serwer)
MAX_RECORDINGS = 150
MAX_HEARD_TEXT = 1000
MAX_FAILURES = 3
DIRECTOR_TIMEOUT = 45.0
#: tyle po pytaniu do modelu bez odpowiedzi uznajemy, że węzeł, który pytał, padł, i pytamy jeszcze raz
STALE_QUESTION = DIRECTOR_TIMEOUT + 30
#: po zakończeniu można jeszcze przez chwilę pobrać nagranie pożegnania
GOODBYE_SECONDS = 180
WORKLET = Path(__file__).resolve().parents[2] / "web" / "worklet.js"


class StartIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consent: bool = False


class SessionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session: str = Field(min_length=20, max_length=100)


#: źródło informacji: (to, co widzi model, wpis w rozmowie, proces)
Source = tuple[dict[str, Any], dict[str, Any], dict[str, Any]]


class CodeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=1, max_length=320)


class LoginIn(CodeIn):
    code: str = Field(min_length=1, max_length=40)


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

    def voice(self, conversation: dict[str, Any], language: str = "") -> str:
        voice = conversation["voice"] or self.settings().voice
        if (language or conversation["language"]) != "pl" and voice.startswith("piper:"):
            return DEFAULT_VOICE
        return voice

    def language(self, conversation: dict[str, Any], accept: str) -> str:
        """Język gościa z przeglądarki, gdy jest obsługiwany i ma czym mówić, inaczej język rozmowy."""
        found = director.pick_language(accept, conversation["language"])
        if found != conversation["language"] and not self.speech.ready(
            self.voice(conversation, found), self.settings().piper.model_dump()
        ):
            return conversation["language"]
        return found

    async def localized(self, conversation: dict[str, Any], language: str) -> dict[str, Any]:
        """Rozmowa z tekstami autora w języku gościa. W języku rozmowy zostają teksty autora."""
        if language == conversation["language"] or not hasattr(self.host, "field_values"):
            return conversation
        return languages.localized(conversation, await self.host.field_values(conversation["id"], language))

    def limits(self, conversation: dict[str, Any]) -> dict[str, int]:
        own = conversation.get("limits") or {}
        return {k: own.get(k) or v for k, v in self.settings().limits.model_dump().items()}

    def problems(self, conversation: dict[str, Any]) -> list[str]:
        """Czego brakuje, żeby dało się rozmawiać: ``recognition`` albo ``voice``."""
        found = [] if self.speech.available("parakeet") else ["recognition"]
        if not self.speech.ready(self.voice(conversation), self.settings().piper.model_dump()):
            found.append("voice")
        return found

    async def outage(self, conversation: dict[str, Any], language: str = "") -> str:
        """Powód, dla którego rozmowa jest teraz niedostępna (braki w instalacji albo serwer mowy), albo pusty."""
        language = language or conversation["language"]
        voice = self.voice(conversation, language)
        piper = self.settings().piper.model_dump()
        if not self.speech.available("parakeet") or not self.speech.ready(voice, piper):
            return "Brakuje rozpoznawania mowy albo głosu."
        return await self.speech.down(voice, piper)

    def conversation(self, token: str) -> dict[str, Any]:
        row = self.store.by_token(token)
        if row is None:
            raise self.fail("Nie ma takiej strony.", 404)
        return {"language": "pl", "access": "link", **row}

    def state(self, conversation: dict[str, Any], key: str, *, ended_ok: bool = False) -> dict[str, Any]:
        state = self.store.session(key, conversation["id"])
        if state is None:
            raise self.fail("Ta rozmowa już nie istnieje.", 410)
        # rozmowa gościa należy do niego, a po zmianie dostępu stare rozmowy bez logowania się kończą
        visitor = conversation.get("visitor")
        if state.get("guest", "") != (visitor["id"] if visitor else ""):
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

    async def info(self, conversation: dict[str, Any]) -> dict[str, Any]:
        """Tylko to, co gość ma zobaczyć: bez celu, zakazów, stylu, wskazówek i procesów."""
        language = conversation.get("guest_language") or conversation["language"]
        available = not await self.outage(conversation, language)
        conversation = await self.localized(conversation, language)
        page = conversation["page"]
        if conversation.get("locked"):
            if conversation["access"] != "guest":  # niezalogowany przy rozmowie dla zalogowanych
                return {"access": "login", "language": language}
            return {
                "access": "guest",
                "needs_guest": True,
                "language": language,
                "title": page["title"] or conversation["name"],
                "look": Page.model_validate(page).look(),
                "can_send": conversation.get("can_send", False),
                "available": available,
            }
        limits = self.limits(conversation)
        visitor = conversation.get("visitor")
        return {
            "access": conversation["access"],
            "language": language,
            **({"guest": {"email": visitor["email"]}} if visitor else {}),
            "title": page["title"] or conversation["name"],
            "intro": page["intro"],
            "look": Page.model_validate(page).look(),
            "fields": [
                {k: f[k] for k in ("key", "name", "type", "required", "labels") if k in f}
                for f in conversation["fields"]
            ],
            "max_seconds": limits["max_minutes"] * 60,
            "keep_days": limits["keep_days"],
            "available": available,
        }

    # ------------------------------------------------------------ rozmowa

    def reply_of(self, state: dict[str, Any], turn: int) -> dict[str, Any]:
        return {
            "reply": {"turn": turn, "sentences": state["transcript"][turn]["sentences"]},
            "values": state["values"],
            "ended": state.get("reason", ""),
        }

    def say(self, state: dict[str, Any], text: str, language: str = "") -> int:
        """``language``: gdy tekst jest w innym języku niż rozmowa (autora bez tłumaczenia), głos czyta go w nim."""
        parts = sentences(text)
        turn = {"who": "agent", "text": " ".join(parts), "sentences": parts}
        if language and language != state.get("language"):
            turn["language"] = language
        state["transcript"].append(turn)
        return len(state["transcript"]) - 1

    def written_in(self, conversation: dict[str, Any], key: str, language: str) -> str:
        """Język tekstu autora: rozmowy gościa, gdy ma tłumaczenie, inaczej języka autora."""
        return language if key in conversation.get("translated", ()) else conversation["language"]

    def stale(self, state: dict[str, Any]) -> bool:
        """Pytanie do modelu zostało bez odpowiedzi (węzeł padł w trakcie)."""
        asked = state.get("asked")
        return (
            asked == state.get("seq")
            and state.get("answered") != asked
            and time.time() - state.get("asked_at", time.time()) > STALE_QUESTION
        )

    def screened(self, conversation: dict[str, Any], state: dict[str, Any], text: str) -> tuple[str, bool]:
        """Strażnik zdań modelu, zanim trafią na stronę i do syntezy. Oddaje tekst i czy coś usunął."""
        language = state.get("language") or conversation["language"]
        protected = director.protected(conversation, language)
        parts = sentences(text)
        kept = [
            part
            for part in parts
            if not guard.leaks(part, protected) and (state.get("lookups") or not guard.claims(part))
        ]
        if len(kept) == len(parts):
            return text, False
        return "\n".join(kept) or director.phrase(language, "cannot"), True

    async def start(self, conversation: dict[str, Any], address: str) -> dict[str, Any]:
        if await self.outage(conversation, conversation.get("guest_language") or ""):
            raise self.fail("Rozmowa jest chwilowo niedostępna.", 409)
        async with self.host.session() as s:
            if await self.host.principal(s, conversation["owner_id"]) is None:
                raise self.fail("Rozmowa jest chwilowo niedostępna.", 409)
        limits = self.limits(conversation)
        key = secrets.token_urlsafe(32)
        language = conversation.get("guest_language") or conversation["language"]
        visitor = conversation.get("visitor")
        conversation = await self.localized(conversation, language)
        greeting = conversation["greeting"].strip()
        state: dict[str, Any] = {
            "transcript": [],
            "values": {},
            "seq": 0,
            "failures": 0,
            "spoken": 0,
            "reason": "",
            "language": language,
            "guest": visitor["id"] if visitor else "",
            "guest_email": visitor["email"] if visitor else "",
            "warned": 0,
            "questions": 0,
            "used": [],
            "lookups": [],
        }
        turn = self.say(
            state,
            greeting or director.phrase(language, "greeting"),
            self.written_in(conversation, "greeting", language) if greeting else "",
        )
        refused = self.store.start_session(
            key,
            conversation["id"],
            # goście z kodem mogą wychodzić jednym adresem (most, biuro), więc liczymy osobę
            f"guest:{visitor['id']}" if visitor else address,
            state,
            starts_per_hour=limits["starts_per_hour"],
            max_parallel=limits["max_parallel"],
            seconds_per_day=limits["minutes_per_day"] * 60,
            keep_days=limits["keep_days"],
        )
        if refused:
            raise self.fail("Teraz nie można rozpocząć rozmowy. Spróbuj później.", 429)
        await self.audit("guest_talk_start", conversation["id"], {"language": language, "guest": state["guest"]})
        return {"session": key, "max_seconds": limits["max_minutes"] * 60, **self.reply_of(state, turn)}

    # ------------------------------------------------------------ procesy w trakcie

    async def sources(self, conversation: dict[str, Any]) -> list[Source]:
        """``(to, co widzi model, wpis rozmowy, proces)``. Prawa właściciela sprawdzane przy każdym pytaniu."""
        refs = conversation.get("processes") or []
        if not refs:
            return []
        found = []
        async with self.host.session() as s:
            actor = await self.host.principal(s, conversation["owner_id"])
            if actor is None:
                return []
            for number, ref in enumerate(refs, 1):
                try:
                    process = await self.host.process(s, actor, ref["id"])
                except DomainError:
                    continue
                source = lookups.offered(number, ref, process, conversation.get("visitor"))
                if source:
                    found.append((source, ref, process))
        return found

    async def start_lookup(
        self,
        conversation: dict[str, Any],
        sources: list[Source],
        wanted: dict[str, Any],
        ip: str,
    ) -> dict[str, Any] | None:
        """Uruchamia proces z parametrami sprawdzonymi przez serwer. ``None``, gdy się nie da."""
        chosen = next((x for x in sources if x[0]["source"] == wanted["source"]), None)
        if chosen is None:
            return None
        source, ref, process = chosen
        values = lookups.parameters(ref, process, wanted["params"], conversation.get("visitor"))
        if values is None:
            return None
        try:
            async with self.host.session() as s:
                run = await self.host.start_guest_process(
                    s,
                    owner_id=conversation["owner_id"],
                    process_id=ref["id"],
                    values=values,
                    label=f"Talker: {conversation['name']}"[:120],
                    ip=ip or None,
                )
        except Exception:  # proces nie może przerwać rozmowy, powód zostaje w logu
            log.warning("Nie udało się uruchomić procesu w trakcie rozmowy", exc_info=True)
            return None
        await self.audit("guest_talk_lookup", conversation["id"], {"process_id": ref["id"], "run_id": run})
        return {
            "run": run,
            "name": process["name"],
            "about": source["about"],
            "say": ref["say"],
            "process": ref["id"],
            "deadline": time.time() + ref.get("timeout", 45),
        }

    def fallback(self, conversation: dict[str, Any], language: str, process_id: str) -> tuple[str, str]:
        """Komunikat zastępczy procesu i język, w którym jest napisany."""
        ref = next((p for p in conversation.get("processes") or [] if p["id"] == process_id), {})
        own = ref.get("fallback", "").strip()
        if own:
            return own, self.written_in(conversation, f"p:{process_id}:fallback", language)
        return director.phrase(language, "no_data"), language

    async def resolve(self, conversation: dict[str, Any], key: str, pending: dict[str, Any]) -> dict[str, Any] | None:
        """Sprawdza uruchomiony proces. Gdy agent ma coś powiedzieć bez pytania modelu, oddaje gotową odpowiedź."""
        activity = None
        try:
            async with self.host.session() as s:
                actor = await self.host.principal(s, conversation["owner_id"])
                if actor is not None:
                    activity = await self.host.process_activity(s, actor, pending["run"])
        except DomainError:
            log.warning("Nie udało się odczytać przebiegu procesu rozmowy", exc_info=True)
        entry: dict[str, Any] = {"about": pending["about"]}
        direct = ""
        if activity and activity["finished"] and activity["status"] == "succeeded":
            result = lookups.allowed(activity["result"], pending["say"])
            entry.update({"result": result} if result else {"status": "no data"})
        elif activity and activity["waiting_for_human"]:
            entry["status"], direct = "taken over by a person", "handoff"
        elif activity and not activity["finished"] and time.time() < pending["deadline"]:
            return None
        else:
            entry["status"], direct = "unavailable", "fallback"

        def done(data: dict[str, Any]) -> int | None:
            if (data.get("pending") or {}).get("run") != pending["run"]:
                return None  # inne żądanie już to obsłużyło
            data["pending"] = None
            data["lookups"].append(entry)
            data["seq"] += 1
            if not direct:
                data["fresh"] = True
                return None
            data["asked"] = data["answered"] = data["seq"]
            language = data["language"]
            if direct == "handoff":
                return self.say(data, director.phrase(language, direct))
            return self.say(data, *self.fallback(conversation, language, pending.get("process", "")))

        state, turn = self.update(key, done)
        if turn is None:
            return None
        return {**self.reply_of(state, turn), "handoff": direct == "handoff"}

    async def speak(self, conversation: dict[str, Any], body: SpeakIn) -> bytes:
        state = self.state(conversation, body.session, ended_ok=True)
        language = state.get("language") or conversation["language"]
        try:
            turn = state["transcript"][body.turn]
            sentence = turn["sentences"][body.index]
        except (IndexError, KeyError):
            raise self.fail("Nie ma takiego zdania.", 404) from None

        def count(data: dict[str, Any]) -> bool:
            total = sum(len(t.get("sentences", [])) for t in data["transcript"])
            data["spoken"] += 1
            return data["spoken"] <= total * 3

        if not self.update(body.session, count)[1]:
            raise self.fail("Zbyt wiele powtórzeń.", 429)
        settings = self.settings()
        voice, speed = self.voice(conversation, language), conversation["speed"]
        # tekst autora bez tłumaczenia czytamy tym samym głosem, ale w jego języku
        language = turn.get("language") or language
        if language != "pl" and voice.startswith("piper:"):
            voice = DEFAULT_VOICE
        cached = (voice, str(speed), settings.hour_style, language, sentence)
        if (audio := self._audio.get(cached)) is None:
            _, audio = await self.speech.say(
                sentence,
                voice,
                speed=speed,
                hour_style=settings.hour_style,
                piper=settings.piper.model_dump(),
                language=language,
            )
            self._audio[cached] = audio
            while len(self._audio) > 32:
                self._audio.popitem(last=False)
        return audio

    async def hear(self, conversation: dict[str, Any], key: str, audio: bytes, heard: str) -> dict[str, Any]:
        """``heard``: „tura:zdanie”, gdy gość przerwał agentowi. Reszty wypowiedzi nie słyszał."""
        language = self.state(conversation, key).get("language") or conversation["language"]

        def record(data: dict[str, Any]) -> bool:
            data["recordings"] = data.get("recordings", 0) + 1
            return data["recordings"] <= MAX_RECORDINGS and len(data["transcript"]) < MAX_TURNS * 2

        if not self.update(key, record)[1]:
            raise self.fail("Rozmowa jest za długa.", 429)
        text = (await self.speech.hear(audio, language))[:MAX_HEARD_TEXT]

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
            data["warned"] = data.get("warned", 0) + guard.attempt(text)

        self.update(key, add)
        return {"heard": text}

    async def reply(self, conversation: dict[str, Any], key: str, ip: str = "") -> dict[str, Any]:
        state = self.state(conversation, key)
        if state.get("pending"):
            direct = await self.resolve(
                await self.localized(conversation, state.get("language") or conversation["language"]),
                key,
                state["pending"],
            )
            if direct:
                return direct
            state = self.state(conversation, key)
        language = state.get("language") or conversation["language"]
        conversation = await self.localized(conversation, language)
        transcript = state["transcript"]
        female = self.voice(conversation, language) in FEMALE_VOICES
        pending = state.get("pending")
        out_of_time = time.time() - state["started"] >= self.limits(conversation)["max_minutes"] * 60
        answer: dict[str, Any] | None = None
        started = None
        final = ""
        nothing = {"reply": None, "values": state["values"], "ended": "", "checking": bool(pending)}

        def claim(data: dict[str, Any]) -> bool:
            """Na jedną wypowiedź gościa (albo wynik procesu) model pytamy raz, także przy wielu żądaniach naraz."""
            now = time.time()
            if data.get("asked") == data["seq"]:
                lost = data.get("answered") != data["seq"] and now - data.get("asked_at", now) > STALE_QUESTION
                if not lost:
                    return False
            data["asked"], data["asked_at"] = data["seq"], now
            data["questions"] = data.get("questions", 0) + 1
            data["fresh"] = False
            return True

        if out_of_time or len(transcript) >= MAX_TURNS * 2 - 1:
            final = "time"
        elif state.get("warned", 0) >= 2:
            final = "abuse"
        elif (transcript[-1]["who"] != "guest" and not state.get("fresh") and not self.stale(state)) or not (
            self.update(key, claim)[1]
        ):
            return nothing
        else:
            sources = []
            if not pending and state.get("asked_lookups", 0) < lookups.MAX_LOOKUPS:
                sources = await self.sources(conversation)
            chosen = self.settings().director
            extra = {"effort": "none"} if chosen.no_thinking and chosen.runtime == "openai-compatible" else {}
            try:
                raw = await asyncio.wait_for(
                    self.host.ask_ai(
                        director.prompt(
                            conversation,
                            transcript,
                            state["values"],
                            dt.date.today(),
                            [source for source, _, _ in sources],
                            state.get("lookups"),
                        ),
                        system=director.system_prompt(language, state.get("warned", 0) > 0, female),
                        runtime=chosen.runtime,
                        model=chosen.model,
                        owner_id=conversation["owner_id"],
                        timeout=DIRECTOR_TIMEOUT,
                        **extra,
                    ),
                    DIRECTOR_TIMEOUT + 15,
                )
                answer = director.parse(raw, conversation)
            except (DomainError, TimeoutError):
                log.warning("Reżyser rozmowy nie odpowiedział", exc_info=True)
            if answer and answer["lookup"] and not pending and not answer["end"]:
                started = await self.start_lookup(conversation, sources, answer["lookup"], ip)

        guarded = False
        spoken = language

        def add(data: dict[str, Any]) -> int | None:
            nonlocal guarded, spoken
            if started:
                # także przy nieaktualnej odpowiedzi: proces już działa i jego wynik się przyda
                data["pending"] = started
                data.setdefault("used", []).append({"run": started["run"], "name": started["name"]})
                data["asked_lookups"] = data.get("asked_lookups", 0) + 1
            if data["seq"] != state["seq"]:
                return None  # gość dopowiedział coś w trakcie: ta odpowiedź jest nieaktualna
            data["answered"] = data["seq"]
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
            end, values = answer["end"], data["values"]
            text, guarded = self.screened(conversation, data, answer["say"])
            if end == "bye":
                data["reason"] = end
            elif end in ("done", "confirm"):
                # koniec przyjmuje serwer: komplet pól i potwierdzone dokładnie te wartości, które pójdą dalej
                if not director.complete(conversation, values):
                    text = director.missing(conversation, language, values)
                elif not values:
                    data["reason"] = "done"
                elif end == "done" and data.get("confirm") == values and data["seq"] > data["confirm_seq"]:
                    data["reason"] = "done"
                else:
                    data["confirm"], data["confirm_seq"] = dict(values), data["seq"]
                    text = director.summary(conversation, language, values, female)
            elif answer["lookup"] and not pending and not started:
                wanted = answer["lookup"]["source"]
                asked = next((ref["id"] for source, ref, _ in sources if source["source"] == wanted), "")
                text, spoken = self.fallback(conversation, language, asked)
            return self.say(data, text, spoken)

        state, turn = self.update(key, add)
        checking = bool(state.get("pending")) and not state.get("reason")
        if turn is None:
            return {"reply": None, "values": state["values"], "ended": "", "checking": checking}
        if guarded:
            await self.audit("guest_talk_guard", conversation["id"], {"turn": turn})
        if state["reason"]:
            await self.audit("guest_talk_end", conversation["id"], {"reason": state["reason"]})
        return {**self.reply_of(state, turn), "checking": checking}

    async def end(self, conversation: dict[str, Any], key: str) -> None:
        state = self.store.session(key, conversation["id"])
        if state is None or state["ended"]:
            return
        self.update(key, lambda data: data.update(reason="guest"))
        await self.audit("guest_talk_end", conversation["id"], {"reason": "guest"})


def _ip(request: Request) -> str:
    return request.client.host if request.client else ""


def _routes(router: APIRouter, talk: Talk, prefix: str, conversation_of: Callable[..., Any]) -> None:
    found = Depends(conversation_of)

    @router.get(prefix or "")
    async def info(conversation: dict[str, Any] = found) -> dict[str, Any]:
        return await talk.info(conversation)

    @router.post(f"{prefix}/start")
    async def start(body: StartIn, request: Request, conversation: dict[str, Any] = found) -> dict[str, Any]:
        if not body.consent:
            raise talk.fail("Rozmowa wymaga zgody.", 422)
        return await talk.start(conversation, _ip(request))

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
    async def reply(body: SessionIn, request: Request, conversation: dict[str, Any] = found) -> dict[str, Any]:
        return await talk.reply(conversation, body.session, _ip(request))

    @router.post(f"{prefix}/end", status_code=204)
    async def end(body: SessionIn, conversation: dict[str, Any] = found) -> None:
        await talk.end(conversation, body.session)


def public_router(talk: Talk) -> APIRouter:
    """Trasy bez logowania. Rozmowa „tylko dla zalogowanych” i „gość z kodem” mówią stronie, że trzeba się zalogować."""
    router = APIRouter()

    async def anyone(token: str, request: Request, x_xbpm_guest: str = Header("", max_length=200)) -> dict[str, Any]:
        conversation = talk.conversation(token)
        conversation["guest_language"] = talk.language(conversation, request.headers.get("accept-language", ""))
        if conversation["access"] == "link":
            return conversation
        if conversation["access"] == "guest":
            visitor = await talk.host.guest_visitor(conversation["id"], x_xbpm_guest) if x_xbpm_guest else None
            if visitor:
                return {**conversation, "visitor": visitor}
        if request.method != "GET":
            raise talk.fail("Ta rozmowa wymaga zalogowania.", 401)
        if conversation["access"] == "guest":
            conversation["can_send"] = await talk.host.guest_can_request(conversation["id"])
        return {**conversation, "locked": True}

    async def for_guests(token: str) -> dict[str, Any]:
        conversation = talk.conversation(token)
        if conversation["access"] != "guest":
            raise talk.fail("Nie ma takiej strony.", 404)
        return conversation

    guests = Depends(for_guests)

    @router.post("/{token}/guest/code", status_code=202)
    async def code(body: CodeIn, request: Request, conversation: dict[str, Any] = guests) -> dict[str, bool]:
        """Odpowiedź jest zawsze taka sama, więc nie zdradza, kto jest gościem."""
        talk.host.guest_request_code(conversation["id"], body.email, _ip(request))
        return {"ok": True}

    @router.post("/{token}/guest/login")
    async def login(body: LoginIn, request: Request, conversation: dict[str, Any] = guests) -> dict[str, str]:
        return {"token": await talk.host.guest_login(conversation["id"], body.email, body.code, _ip(request))}

    @router.post("/{token}/guest/logout", status_code=204)
    async def logout(x_xbpm_guest: str = Header("", max_length=200), _: dict[str, Any] = guests) -> None:
        if x_xbpm_guest:
            await talk.host.guest_logout(x_xbpm_guest)

    @router.get("/{token}/worklet")  # bez kropki: most przepuszcza tylko takie człony adresu
    async def worklet(token: str) -> Response:
        talk.conversation(token)
        return FileResponse(WORKLET, media_type="text/javascript")

    _routes(router, talk, "/{token}", anyone)
    return router


def private_routes(router: APIRouter, talk: Talk) -> None:
    """Te same trasy dla zalogowanych, pod ``/api/x/talker/talk``."""
    user = Depends(talk.host.current_user)

    async def logged(request: Request, x_talk_token: str = Header("", max_length=200), _: Any = user) -> dict[str, Any]:
        conversation = talk.conversation(x_talk_token)
        if conversation["access"] == "guest":  # konto XBPM nie zastępuje kodu gościa
            raise talk.fail("Ta rozmowa wymaga kodu.", 401)
        conversation["guest_language"] = talk.language(conversation, request.headers.get("accept-language", ""))
        return conversation

    _routes(router, talk, "/talk", logged)
