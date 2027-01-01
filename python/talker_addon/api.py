# SPDX-License-Identifier: Apache-2.0
"""API dodatku pod ``/api/x/talker``.

Rozmowę tworzy osoba z prawem do zarządzania procesami. Widzi ją właściciel, administrator i wskazani użytkownicy
(okno udostępniania XBPM), zmienia właściciel albo administrator. Ustawienia zmienia administrator
(``settings.manage``). Procesy rozmowy będą działać z prawami właściciela, więc to on musi mieć do nich dostęp.
"""

from __future__ import annotations

import base64
import secrets
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from talker_addon import agent, journal
from talker_addon.languages import option_key, sections_of, texts
from talker_addon.model import Access, ConversationIn, Settings
from talker_addon.read_aloud import ReadAloud
from talker_addon.speech import PIPER_VOICES, SUPERTONIC_VOICES, VOICES, Speech
from talker_addon.spoken import spoken
from talker_addon.store import Store
from talker_addon.talk import Talk, private_routes, public_router


class SpokenIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(max_length=600)
    language: Literal["pl", "en"] = "pl"


class PreviewIn(SpokenIn):
    voice: str = ""
    speed: float = Field(1.0, ge=0.7, le=1.4)


def voice_label(voice: str) -> str:
    kind, name = voice.split(":", 1)
    if kind == "supertonic":
        return f"Supertonic {int(name):02d}"  # jak pliki próbek: supertonic-07
    return f"Piper {name.split('-')[1]}"


def create_router(host: Any) -> APIRouter:
    store = Store(host.data_dir)
    speech = Speech(host.data_dir)
    router = APIRouter(tags=["talker"])
    router.speech = speech  # type: ignore[attr-defined]
    router.store = store  # type: ignore[attr-defined]
    session = Depends(host.db_session)
    user = Depends(host.current_user)
    viewer = Depends(host.require("talker.view"))
    author = Depends(host.require("talker.manage"))
    manage = Depends(host.require("settings.manage"))
    server_admin = Depends(host.admin)
    talk = Talk(host, store, speech)
    router.talk = talk  # type: ignore[attr-defined]
    private_routes(router, talk)
    log = journal.Journal(host, store, talk)
    journal.routes(router, log)
    router.agent_tools = agent.agent_tools(host, store, log)  # type: ignore[attr-defined]
    router.public_api = public_router(talk)  # type: ignore[attr-defined]

    def settings() -> Settings:
        return Settings.model_validate(store.settings())

    async def server_token() -> str:
        credential = settings().speech.credential_id
        return str(await host.api_key(credential)) if credential else ""

    speech.server_url = lambda: settings().speech.url
    speech.server_token = server_token
    router.read_aloud = ReadAloud(speech, settings)  # type: ignore[attr-defined]

    def view(actor: Any, ident: str) -> dict[str, Any]:
        row = store.conversation(ident)
        if row is None or not host.can_view(actor, ident, row["owner_id"], row["visibility"]):
            raise host.error("Nie ma takiej rozmowy albo nie masz do niej dostępu.", 404)
        return row

    def edit(actor: Any, ident: str) -> dict[str, Any]:
        row = view(actor, ident)
        if not host.can_edit(actor, row["owner_id"]):
            raise host.error("Rozmowę zmienia jej właściciel albo administrator.", 403)
        return row

    def public(actor: Any, row: dict[str, Any]) -> dict[str, Any]:
        row = {"access": "link", "external": False, **row}
        can_edit = host.can_edit(actor, row["owner_id"])
        link = (
            {
                "has_link": store.has_link(row["id"]),
                "link_in_mail": bool(store.sealed_link(row["id"])),
                "problems": talk.problems(row),
            }
            if can_edit
            else {}
        )
        options = {f["key"]: {o: option_key(o) for o in f["options"]} for f in row["fields"] if f["options"]}
        titles = (s["title"] for s in sections_of(row.get("page") or {}))
        sections = {title: option_key(title) for title in titles if title}
        return {**row, **link, "can_edit": can_edit, "option_keys": options, "section_keys": sections}

    async def checked_processes(
        s: AsyncSession, actor: Any, owner_id: str, body: ConversationIn, before: dict[str, Any] | None
    ) -> list[dict[str, str]]:
        """Nowo dodany proces musi widzieć i ten, kto go dodaje, i właściciel. Nazwę bierzemy z XBPM."""
        kept = {p["id"]: p["name"] for p in (before or {}).get("processes", [])}
        owner = actor if owner_id == actor.user_id else await host.principal(s, owner_id)
        result: list[dict[str, str]] = []
        for ref in body.processes:
            if any(p["id"] == ref.id for p in result):
                continue
            own = ref.model_dump(exclude={"id", "name"})
            if ref.id in kept:
                result.append({"id": ref.id, "name": kept[ref.id], **own})
                continue
            found = await host.process(s, actor, ref.id)
            theirs = await host.process(s, owner, ref.id) if found and owner else None
            if not found or not theirs or not theirs["startable"]:
                raise host.error("Tego procesu nie da się dodać: właściciel rozmowy nie może go uruchomić.")
            result.append({"id": ref.id, "name": theirs["name"], **own})
        return result

    async def data_of(
        s: AsyncSession, actor: Any, owner_id: str, body: ConversationIn, before: dict[str, Any] | None
    ) -> dict[str, Any]:
        if body.access == "guest" and not hasattr(host, "guest_visitor"):
            raise host.error("Goście z kodem wymagają nowszej wersji XBPM.")
        data = body.model_dump()
        data["processes"] = await checked_processes(s, actor, owner_id, body, before)
        return data

    async def pages_with(s: AsyncSession, ident: str, actor: Any = None) -> list[dict[str, str]]:
        """Strony XBPM z tą rozmową. Starszy XBPM nie ma klocków dodatków."""
        return await host.pages_with(s, "conversation", ident, actor) if hasattr(host, "pages_with") else []

    # ------------------------------------------------------------ rozmowy

    @router.get("/conversations")
    async def conversations(
        q: str = "",
        limit: int = Query(20, ge=1, le=1000),
        offset: int = Query(0, ge=0),
        editable: bool = False,
        actor: Any = viewer,
    ) -> dict[str, Any]:
        needle = q.strip().casefold()
        found = [
            {
                **{k: r[k] for k in ("id", "name", "visibility", "updated", "language")},
                "fields": len(r["fields"]),
                "can_edit": host.can_edit(actor, r["owner_id"]),
            }
            for r in store.conversations()
            if needle in r["name"].casefold()
            and host.can_view(actor, r["id"], r["owner_id"], r["visibility"])
            and (not editable or host.can_edit(actor, r["owner_id"]))
        ]
        return {"items": found[offset : offset + limit], "total": len(found)}

    @router.post("/conversations", status_code=201)
    async def add(body: ConversationIn, actor: Any = author, s: AsyncSession = session) -> dict[str, Any]:
        data = await data_of(s, actor, actor.user_id, body, None)
        ident = store.add(actor.user_id, data)
        try:
            host.record_audit(s, "conversation_create", ident, {"name": data["name"]}, actor_id=actor.user_id)
            await s.commit()
        except BaseException:
            store.delete(ident)
            raise
        return public(actor, view(actor, ident))

    @router.get("/conversations/{ident}")
    async def detail(ident: str, actor: Any = viewer, s: AsyncSession = session) -> dict[str, Any]:
        row = view(actor, ident)
        found = public(actor, row)
        if found.get("problems") == [] and await talk.outage({"language": "pl", **row}):
            found["problems"] = ["server"]
        return {**found, "pages": await pages_with(s, ident, actor)}

    @router.put("/conversations/{ident}")
    async def change(
        ident: str, body: ConversationIn, actor: Any = author, s: AsyncSession = session
    ) -> dict[str, Any]:
        row = edit(actor, ident)
        data = await data_of(s, actor, row["owner_id"], body, row)
        store.save(ident, data)
        if hasattr(host, "forget_field_values"):  # tłumaczenia usuniętych pól, opcji i procesów
            for gone in texts(row).keys() - texts(data).keys():
                await host.forget_field_values(s, ident, gone)
        if data["access"] != "guest":
            store.forget_sealed_link(ident)
        host.record_audit(
            s,
            "conversation_update",
            ident,
            {"name": data["name"], "processes": [p["id"] for p in data["processes"]]},
            actor_id=actor.user_id,
        )
        await s.commit()
        return public(actor, view(actor, ident))

    @router.delete("/conversations/{ident}", status_code=204)
    async def delete(ident: str, actor: Any = author, s: AsyncSession = session) -> None:
        row = edit(actor, ident)
        if await pages_with(s, ident):
            raise host.error("Ta rozmowa jest na stronie XBPM. Najpierw usuń ją ze strony.", 409)
        host.record_audit(s, "conversation_delete", ident, {"name": row["name"]}, actor_id=actor.user_id)
        if hasattr(host, "guest_forget"):
            await host.guest_forget(s, ident)
        if hasattr(host, "forget_field_values"):
            await host.forget_field_values(s, ident)
        await s.commit()
        store.delete(ident)

    # ------------------------------------------------------------ link dla gościa

    @router.put("/conversations/{ident}/access")
    async def set_access(ident: str, body: Access, actor: Any = author, s: AsyncSession = session) -> dict[str, Any]:
        row = edit(actor, ident)
        if body.access == "guest" and not hasattr(host, "guest_visitor"):
            raise host.error("Goście z kodem wymagają nowszej wersji XBPM.")
        kept = {k: v for k, v in row.items() if k not in ("id", "owner_id", "visibility", "updated")}
        store.save(ident, {**kept, **body.model_dump()})
        if body.access != "guest":
            store.forget_sealed_link(ident)
        host.record_audit(s, "conversation_update", ident, {"name": row["name"]}, actor_id=actor.user_id)
        await s.commit()
        return public(actor, view(actor, ident))

    @router.post("/conversations/{ident}/link", status_code=201)
    async def make_link(ident: str, actor: Any = author, s: AsyncSession = session) -> dict[str, str]:
        """Nowy link zastępuje poprzedni. Widać go tylko teraz: w bazie zostaje skrót."""
        row = edit(actor, ident)
        token = secrets.token_urlsafe(24)
        host.record_audit(s, "link_create", ident, {"name": row["name"]}, actor_id=actor.user_id)
        await s.commit()
        guests = row.get("access") == "guest"
        store.set_link(ident, token, host.seal(token, ident) if guests else "")
        return {"path": f"/public/x/{host.addon_id}/{token}"}

    @router.delete("/conversations/{ident}/link", status_code=204)
    async def drop_link(ident: str, actor: Any = author, s: AsyncSession = session) -> None:
        row = edit(actor, ident)
        host.record_audit(s, "link_delete", ident, {"name": row["name"]}, actor_id=actor.user_id)
        await s.commit()
        store.drop_link(ident)

    @router.get("/process-options")
    async def process_options(
        q: str = "",
        ids: str = "",
        limit: int = Query(20, ge=1, le=200),
        offset: int = Query(0, ge=0),
        actor: Any = author,
        s: AsyncSession = session,
    ) -> dict[str, Any]:
        if ids:
            found = [await host.process(s, actor, i) for i in ids.split(",")[:200]]
            items = [{"id": p["id"], "name": p["name"]} for p in found if p]
            return {"items": items, "total": len(items)}
        result: dict[str, Any] = await host.processes(s, actor, q, limit, offset)
        return result

    @router.get("/processes/{process_id}/inputs")
    async def process_inputs(process_id: str, actor: Any = author, s: AsyncSession = session) -> list[dict[str, str]]:
        """Pola startu procesu, żeby wskazać te, które wypełnia serwer danymi gościa."""
        found = await host.process(s, actor, process_id)
        if not found:
            raise host.error("Nie ma takiego procesu albo nie masz do niego dostępu.", 404)
        return [{"key": f["key"], "label": f["label"] or f["key"], "type": f["type"]} for f in found["inputs"]]

    # ------------------------------------------------------------ głos

    @router.get("/options")
    async def options(_: Any = viewer) -> dict[str, Any]:
        """To, czego potrzebuje edytor rozmowy: wartości domyślne i głosy."""
        current = settings()
        piper = current.piper.model_dump()
        return {
            "mode": current.mode,
            "guests": hasattr(host, "guest_visitor"),
            "translations": hasattr(host, "field_values"),
            "voice": current.voice,
            "limits": current.limits.model_dump(),
            "voices": [{"id": v, "label": voice_label(v), "ready": speech.ready(v, piper)} for v in VOICES],
        }

    @router.post("/spoken")
    async def read_as(body: SpokenIn, _: Any = viewer) -> dict[str, str]:
        """Jak agent przeczyta tekst: liczby, daty i kwoty słownie."""
        return {"text": spoken(body.text, settings().hour_style, body.language)}

    @router.post("/preview")
    async def preview(body: PreviewIn, actor: Any = user) -> dict[str, str]:
        # synteza obciąża serwer: tylko dla autorów rozmów i osób od ustawień
        if not (actor.can("talker.manage") or actor.can("settings.manage")):
            raise host.error("Odsłuch jest dla autorów rozmów.", 403)
        current = settings()
        read, audio = await speech.say(
            body.text,
            body.voice or current.voice,
            speed=body.speed,
            hour_style=current.hour_style,
            piper=current.piper.model_dump(),
            language=body.language,
        )
        return {"spoken": read, "audio": base64.b64encode(audio).decode()}

    # ------------------------------------------------------------ ustawienia

    async def credential_name(s: AsyncSession, actor: Any, credential_id: str) -> str:
        """Nazwę widzi tylko osoba z prawem do poświadczeń."""
        if not credential_id or not actor.can("credential.manage"):
            return ""
        found = await host.api_credentials(s, actor, limit=200)
        return next((c["name"] for c in found["items"] if c["id"] == credential_id), "")

    async def settings_view(s: AsyncSession, actor: Any, current: Settings) -> dict[str, Any]:
        return {
            **current.model_dump(),
            "credential_name": await credential_name(s, actor, current.openai.credential_id),
            "speech_credential_name": await credential_name(s, actor, current.speech.credential_id),
            "components": await speech.overview(),
            "voices": [{"id": v, "label": voice_label(v)} for v in VOICES],
            "counts": {"supertonic": SUPERTONIC_VOICES, "piper": len(PIPER_VOICES)},
            "data_dir": str(host.data_dir),
        }

    @router.get("/settings")
    async def get_settings(actor: Any = manage, s: AsyncSession = session) -> dict[str, Any]:
        return await settings_view(s, actor, settings())

    @router.put("/settings")
    async def put_settings(body: Settings, actor: Any = manage, s: AsyncSession = session) -> dict[str, Any]:
        credential = body.openai.credential_id
        if credential and credential != settings().openai.credential_id:
            await host.check_api_credential(s, actor, credential)
        # także przy zmianie samego adresu: token poszedłby pod nowy adres
        if body.speech.credential_id and body.speech != settings().speech:
            await host.check_api_credential(s, actor, body.speech.credential_id)
        store.save_settings(body.model_dump())
        host.record_audit(
            s,
            "settings_update",
            "settings",
            {
                "mode": body.mode,
                "piper_url": body.piper.url,
                "credential_id": credential,
                "speech_url": body.speech.url,
                "speech_credential_id": body.speech.credential_id,
            },
            actor_id=actor.user_id,
        )
        await s.commit()
        return await settings_view(s, actor, body)

    @router.get("/credential-options")
    async def credential_options(
        q: str = "",
        ids: str = "",
        limit: int = Query(20, ge=1, le=100),
        offset: int = Query(0, ge=0),
        actor: Any = manage,
        s: AsyncSession = session,
    ) -> dict[str, Any]:
        if ids:
            name = await credential_name(s, actor, ids)
            return {"items": [{"id": ids, "name": name}] if name else [], "total": 1 if name else 0}
        result: dict[str, Any] = await host.api_credentials(s, actor, q, limit, offset)
        return result

    @router.post("/components/{component}", status_code=202)
    async def install(component: str, actor: Any = server_admin, s: AsyncSession = session) -> dict[str, Any]:
        """Pobranie bibliotek i modelu to uruchomienie obcego kodu na serwerze, dlatego tylko administrator serwera."""
        await speech.install(component)
        host.record_audit(s, "component_install", component, {}, actor_id=actor.user_id)
        await s.commit()
        return {"components": await speech.overview()}

    @router.delete("/components/{component}")
    async def remove(component: str, actor: Any = server_admin, s: AsyncSession = session) -> dict[str, Any]:
        await speech.remove(component)
        host.record_audit(s, "component_remove", component, {}, actor_id=actor.user_id)
        await s.commit()
        return {"components": await speech.overview()}

    @router.post("/piper/check")
    async def check_piper(_: Any = manage) -> dict[str, Any]:
        return {"voices": await speech.check_piper(settings().piper.model_dump())}

    # ------------------------------------------------------------ punkty zaczepienia XBPM

    async def get_shared(ident: str) -> dict[str, Any] | None:
        row = store.conversation(ident)
        return {k: row[k] for k in ("owner_id", "name", "visibility")} if row else None

    async def set_visibility(ident: str, visibility: str) -> None:
        store.set_visibility(ident, visibility)

    async def find_ids(prefix: str) -> list[str]:
        return [r["id"] for r in store.conversations() if r["id"].startswith(prefix)]

    async def credential_usage(_s: AsyncSession, credential_id: str) -> list[str]:
        used = (settings().openai.credential_id, settings().speech.credential_id)
        # XBPM bez `usage_ref` sam nie pokaże tu linku
        ref = getattr(host, "usage_ref", lambda label, _to: label)
        return [ref("ustawienia dodatku „Talker”", "/settings?tab=addons")] if credential_id in used else []

    async def uninstall(s: AsyncSession, _actor: Any) -> None:
        for service in await host.triggers(s):
            await host.delete_trigger(s, service["id"])
        speech.stop()

    async def public_external(token: str) -> bool:
        """Przez most tylko rozmowa z linkiem, którą autor otworzył na zewnątrz."""
        row = store.by_token(token)
        return bool(row and row.get("access", "link") != "login" and row.get("external"))

    async def guest_subjects(_s: AsyncSession, ident: str) -> dict[str, Any] | None:
        """Element z gośćmi dla modułu gości XBPM: właściciel, nazwa i strona, do której prowadzi wiadomość."""
        row = store.conversation(ident)
        if row is None:
            return None
        sealed = store.sealed_link(ident)
        token = host.unseal(sealed, ident) if sealed else ""
        return {
            "owner_id": row["owner_id"],
            "name": row["page"]["title"] or row["name"],
            "path": f"/public/x/{host.addon_id}/{token}" if token else "",
            "external": bool(row.get("external")),
            "to": f"/addons/{host.addon_id}/{ident}/guests",
        }

    async def field_owners(_s: AsyncSession, ident: str) -> str | None:
        """Kto może czytać i zapisywać teksty rozmowy w innych językach (właściciel albo administrator)."""
        row = store.conversation(ident)
        return row["owner_id"] if row else None

    # klocek „Rozmowa z agentem” na stronach XBPM: pokazać można rozmowę, którą się zmienia, bo to jak włączenie linku

    async def block_choices(
        _s: AsyncSession, actor: Any, *, q: str, ids: list[str], limit: int, offset: int
    ) -> dict[str, Any]:
        needle = q.strip().casefold()
        found = [
            {"id": r["id"], "name": r["name"]}
            for r in store.conversations()
            if (r["id"] in ids if ids else needle in r["name"].casefold()) and may_show(actor, r)
        ]
        return {"items": found[offset : offset + limit], "total": len(found)}

    def may_show(actor: Any, row: dict[str, Any]) -> bool:
        return bool(actor.can("talker.manage") and host.can_edit(actor, row["owner_id"]))

    async def block_allowed(_s: AsyncSession, actor: Any, ident: str) -> bool:
        row = store.conversation(ident)
        return row is not None and may_show(actor, row)

    async def block_open(_s: AsyncSession, ident: str) -> str | None:
        if store.conversation(ident) is None:
            return None
        token = secrets.token_urlsafe(24)
        store.add_ticket(ident, token)
        return token

    router.page_blocks = {  # type: ignore[attr-defined]
        "conversation": {
            "label": {"pl": "Rozmowa z agentem", "en": "Conversation with an agent"},
            "hint": {"pl": "rozmowa głosowa z Talkera", "en": "voice conversation from Talker"},
            "choices": block_choices,
            "allowed": block_allowed,
            "open": block_open,
        }
    }
    router.field_owners = field_owners  # type: ignore[attr-defined]
    router.public_external = public_external  # type: ignore[attr-defined]
    router.guest_subjects = guest_subjects  # type: ignore[attr-defined]
    router.share_kinds = {  # type: ignore[attr-defined]
        "conversation": {"label": "rozmowa", "get": get_shared, "set_visibility": set_visibility, "find": find_ids}
    }
    router.credential_usage = credential_usage  # type: ignore[attr-defined]
    router.uninstall = uninstall  # type: ignore[attr-defined]
    return router
