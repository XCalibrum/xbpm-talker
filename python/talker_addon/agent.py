# SPDX-License-Identifier: Apache-2.0
"""Narzędzia dla agentów XBPM (``router.agent_tools``): rozmowa z opisu słowami, z prawami człowieka przebiegu.

Link dla gościa, dostęp, procesy widoczne dla gościa i limity ustawia tylko człowiek. Rozmowy z włączonym linkiem
agent nie zmienia ani nie usuwa, bo słyszałby to od razu gość. Przy obcych danych w przebiegu nic nie zapisuje.
"""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from talker_addon.journal import EVENT, Journal, TriggerIn
from talker_addon.languages import texts
from talker_addon.model import BLOCKS, ICONS, ConversationIn
from talker_addon.store import Store

#: to, co agent może ustawić w rozmowie
EDITABLE = ("name", "goal", "fields", "forbidden", "greeting", "language", "style", "page")

_FIELD = {
    "type": "object",
    "properties": {
        "key": {"type": "string", "description": "klucz istniejącego pola, przy nowym pomiń"},
        "name": {"type": "string"},
        "type": {
            "type": "string",
            "enum": ["text", "number", "date", "time", "boolean", "choice", "amount", "phone", "email"],
        },
        "required": {"type": "boolean"},
        "hint": {"type": "string", "description": "wskazówka dla agenta rozmowy"},
        "options": {"type": "array", "items": {"type": "string"}, "description": "tylko type=choice"},
    },
    "required": ["name"],
    "additionalProperties": False,
}

_PROPERTIES: dict[str, Any] = {
    "name": {"type": "string"},
    "goal": {"type": "string", "description": "cel rozmowy, czyta go model"},
    "fields": {"type": "array", "items": _FIELD, "description": "czego agent ma się dowiedzieć (cała lista)"},
    "forbidden": {"type": "string", "description": "czego nie mówić, linia to jeden zakaz (bez tajemnic)"},
    "greeting": {"type": "string"},
    "language": {"type": "string", "enum": ["pl", "en"]},
    "style": {"type": "string"},
    "page": {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "intro": {"type": "string"},
            "accent": {"type": "string", "description": "kolor #rrggbb"},
            "theme": {"type": "string", "enum": ["auto", "light", "dark"]},
            "background": {"type": "string", "enum": ["plain", "soft", "gradient", "glow"]},
            "icon": {"type": "string", "enum": list(ICONS)},
            "button": {"type": "string", "enum": ["circle", "pill"], "description": "pill = przycisk z napisem"},
            "start_label": {"type": "string", "description": "napis przycisku startu"},
            "order": {"type": "array", "items": {"type": "string", "enum": list(BLOCKS)}},
            "hidden": {"type": "array", "items": {"type": "string", "enum": ["intro", "captions", "fields"]}},
        },
        "additionalProperties": False,
    },
}


def _schema(properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": required, "additionalProperties": False}


def agent_tools(host: Any, store: Store, journal: Journal) -> dict[str, Any]:
    def trusted(call: Any) -> None:
        call.actor.require("talker.manage")
        if call.foreign:
            raise host.error("Przebieg czytał dane spoza firmy, więc rozmowę zmieni człowiek.", 403)

    def checked(data: dict[str, Any]) -> dict[str, Any]:
        try:
            return ConversationIn.model_validate(data).model_dump()
        except ValidationError as exc:
            found = "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()[:5])
            raise host.error(f"Zły opis rozmowy. {found}") from None

    async def draft(call: Any, ident: str) -> dict[str, Any]:
        """Rozmowa, którą ta osoba zmienia i której nikt z zewnątrz jeszcze nie otworzy."""
        row = journal.editable(call.actor, ident)
        if store.has_link(ident):
            raise host.error("Rozmowa ma włączony link dla gości. Człowiek najpierw wyłącza link.", 409)
        if hasattr(host, "pages_with") and await host.pages_with(call.session, "conversation", ident):
            raise host.error("Rozmowa jest na stronie XBPM. Człowiek najpierw usuwa ją ze strony.", 409)
        return row

    async def conversations(call: Any, args: dict[str, Any]) -> dict[str, Any]:
        call.actor.require("talker.manage")
        needle = str(args.get("q") or "").strip().casefold()
        found = [
            {"id": r["id"], "name": r["name"], "language": r.get("language", "pl"), "has_link": store.has_link(r["id"])}
            for r in store.conversations()
            if needle in r["name"].casefold() and host.can_edit(call.actor, r["owner_id"])
        ]
        return {"conversations": found[:50], "total": len(found)}

    async def get(call: Any, args: dict[str, Any]) -> dict[str, Any]:
        row = journal.editable(call.actor, str(args.get("id") or ""))
        found = {k: row.get(k) for k in EDITABLE}
        # obrazek to dziesiątki tysięcy znaków, agentowi wystarczy wiedzieć, że jest
        found["page"] = {**(row.get("page") or {}), "image": bool((row.get("page") or {}).get("image"))}
        return {"id": row["id"], "has_link": store.has_link(row["id"]), **found}

    async def create(call: Any, args: dict[str, Any]) -> dict[str, Any]:
        trusted(call)
        data = checked({k: v for k, v in args.items() if k in EDITABLE})
        ident = store.add(call.actor.user_id, data)
        return {"id": ident, "name": data["name"]}

    async def update(call: Any, args: dict[str, Any]) -> dict[str, Any]:
        trusted(call)
        ident = str(args["id"])
        row = await draft(call, ident)
        before = {k: row[k] for k in ConversationIn.model_fields if k in row}
        changes = {k: v for k, v in args.items() if k in EDITABLE}
        if "fields" in changes:  # to samo pole zachowuje klucz, po nim proces dostaje wartość
            keys = {f["name"]: f["key"] for f in before.get("fields", [])}
            changes["fields"] = [{"key": keys.get(f.get("name"), ""), **f} for f in changes["fields"]]
        if "page" in changes:
            changes["page"] = {**before.get("page", {}), **changes["page"]}
        data = checked({**before, **changes})
        store.save(ident, data)
        if hasattr(host, "forget_field_values"):
            for gone in texts(row).keys() - texts(data).keys():
                await host.forget_field_values(call.session, ident, gone)
        return {"id": ident, "name": data["name"]}

    async def delete(call: Any, args: dict[str, Any]) -> dict[str, Any]:
        trusted(call)
        ident = str(args["id"])
        await draft(call, ident)
        if hasattr(host, "guest_forget"):
            await host.guest_forget(call.session, ident)
        if hasattr(host, "forget_field_values"):
            await host.forget_field_values(call.session, ident)
        store.delete(ident)
        return {"id": ident, "deleted": True}

    async def create_trigger(call: Any, args: dict[str, Any]) -> dict[str, Any]:
        call.actor.require("trigger.manage")
        if call.foreign:
            raise host.error("Przebieg czytał dane spoza firmy, więc wyzwalacz założy człowiek.", 403)
        body = TriggerIn(
            conversation_id=str(args.get("conversation_id") or ""),
            name=str(args.get("name") or ""),
            event_name=str(args.get("event_name") or EVENT),
            interrupted=args.get("interrupted") is True,
        )
        saved = await journal.save_trigger(call.session, call.actor, None, body)
        conversation = journal.conversation(body.conversation_id)
        keys = [f["key"] for f in conversation["fields"]]
        return {
            "id": saved,
            "name": body.name,
            "event_name": body.event_name,
            "event_fields": [*keys, "summary", "transcript", "completed", "end_reason", "seconds", "guest_email"],
        }

    ident = {"id": {"type": "string"}}
    return {
        "scopes": ["processes", "triggers"],
        "tools": [
            {
                "name": "conversations",
                "description": "Rozmowy głosowe dodatku Talker, które możesz zmieniać: id, nazwa, czy mają link.",
                "input_schema": _schema({"q": {"type": "string"}}, []),
                "run": conversations,
            },
            {
                "name": "get_conversation",
                "description": "Ustawienia rozmowy Talker (cel, pola z kluczami, zakazy, powitanie, strona).",
                "input_schema": _schema(ident, ["id"]),
                "run": get,
            },
            {
                "name": "create_conversation",
                "effect": "create",
                "link": "/addons/talker/{}",
                "description": "Nowa rozmowa głosowa Talker z opisu: cel i pola do zebrania. Link dla gościa włącza "
                "człowiek na ekranie rozmowy, tam też wybiera dostęp i procesy w trakcie.",
                "input_schema": _schema(_PROPERTIES, ["name", "goal"]),
                "run": create,
            },
            {
                "name": "update_conversation",
                "effect": "update",
                "link": "/addons/talker/{}",
                "description": "Zmienia rozmowę Talker bez włączonego linku. Podaj tylko to, co się zmienia "
                "(fields to cała lista).",
                "input_schema": _schema({**ident, **_PROPERTIES}, ["id"]),
                "run": update,
            },
            {
                "name": "delete_conversation",
                "effect": "delete",
                "link": "/addons/talker/{}",
                "description": "Usuwa rozmowę Talker bez włączonego linku, z jej dziennikiem.",
                "input_schema": _schema(ident, ["id"]),
                "run": delete,
            },
            {
                "name": "create_trigger",
                "effect": "create",
                "link": "/config/triggers/{}",
                "description": "Usługa wyzwalająca „Rozmowa”: po rozmowie uruchamiają się procesy z bloczkiem "
                "„Zdarzenie” o nazwie event_name. Parametry procesu o kluczach pól rozmowy wypełniają się same.",
                "input_schema": _schema(
                    {
                        "conversation_id": {"type": "string"},
                        "name": {"type": "string"},
                        "event_name": {"type": "string"},
                        "interrupted": {"type": "boolean", "description": "także rozmowy przerwane"},
                    },
                    ["conversation_id", "name", "event_name"],
                ),
                "run": create_trigger,
            },
        ],
    }
