# SPDX-License-Identifier: Apache-2.0
"""Teksty autora w języku gościa. Autor wpisuje je przy polach ikoną tłumaczeń (jak w formularzach XBPM), a brak
tłumaczenia oznacza tekst autora.

Tłumaczy się tylko to, co gość widzi i co czyta agent. Klucze pól, wartości opcji i wszystko, co idzie dalej do
procesów, zostaje w języku autora: tłumaczona opcja to tylko jej nazwa do pokazania i wypowiedzenia.
"""

from __future__ import annotations

import copy
import hashlib
from typing import Any


def option_key(option: str) -> str:
    """Po treści opcji, nie po kolejności: przestawienie opcji nie może pomylić tłumaczeń."""
    return hashlib.sha256(option.encode()).hexdigest()[:12]


def sections_of(page: dict[str, Any]) -> list[dict[str, Any]]:
    """Sekcje „Ustaleń” ze wszystkich ekranów."""
    layouts = [page, *(page.get("screens") or {}).values()]
    return [section for layout in layouts for section in layout.get("sections") or []]


def texts(conversation: dict[str, Any]) -> dict[str, tuple[str, int]]:
    """``pole -> (tekst autora, najdłuższe tłumaczenie)``. Puste teksty też: ich tłumaczeń nie usuwamy."""
    page = conversation["page"]
    found = {
        "name": (conversation["name"], 100),
        "title": (page["title"], 120),
        "intro": (page["intro"], 4000),
        "start_label": (page.get("start_label", ""), 60),
        "notice": (page.get("notice", ""), 300),
        "data_note": (page.get("data_note", ""), 800),
        "consent": (page.get("consent", ""), 200),
        "hint": (page.get("hint", ""), 300),
        "greeting": (conversation["greeting"], 600),
        "goal": (conversation["goal"], 4000),
        "forbidden": (conversation["forbidden"], 4000),
        "style": (conversation["style"], 2000),
    }
    for name, layout in (page.get("screens") or {}).items():
        found[f"intro:{name}"] = (layout.get("intro", ""), 4000)
    for key, limit in (("end_button", 60), ("farewell", 300), ("again_button", 60), ("off_title", 120), ("off_text", 600)):
        found[key] = (page.get(key, ""), limit)
    for section in sections_of(page):
        found[f"section:{option_key(section['title'])}"] = (section["title"], 80)
    for field in conversation["fields"]:
        prefix = f"f:{field['key']}:"
        found[f"{prefix}name"] = (field["name"], 80)
        found[f"{prefix}hint"] = (field["hint"], 300)
        for option in field["options"]:
            found[f"{prefix}o:{option_key(option)}"] = (option, 80)
    for process in conversation.get("processes") or []:
        found[f"p:{process['id']}:use"] = (process.get("use", ""), 300)
        found[f"p:{process['id']}:fallback"] = (process.get("fallback", ""), 600)
    return found


def _labels(options: list[str], wanted: dict[str, str]) -> dict[str, str]:
    """``opcja -> nazwa``. Gdy dwie opcje dostałyby tę samą nazwę, nie da się rozpoznać wyboru gościa, więc zostają
    nazwy autora."""
    labels = {option: wanted.get(option, option) for option in options}
    used: dict[str, str] = {}
    for option, label in labels.items():
        for text in (option, label):
            if used.setdefault(text.casefold(), option) != option:
                return {option: option for option in options}
    return labels


def localized(conversation: dict[str, Any], translated: dict[str, str]) -> dict[str, Any]:
    """Kopia rozmowy z tekstami w języku gościa. ``original`` trzyma teksty autora dla strażnika."""
    ready = {
        key: translated[key].strip()[:limit]
        for key, (text, limit) in texts(conversation).items()
        if text.strip() and translated.get(key, "").strip()
    }
    result = copy.deepcopy(conversation)
    result["original"] = conversation
    result["translated"] = sorted(ready)
    page = result["page"]
    if page["title"]:
        page["title"] = ready.get("title", page["title"])
    else:
        page["title"] = ready.get("name", "")
    page["intro"] = ready.get("intro", page["intro"])
    words = ("start_label", "notice", "data_note", "consent", "hint", "end_button", "farewell", "again_button")
    for key in (*words, "off_title", "off_text"):
        page[key] = ready.get(key, page.get(key, ""))
    for name, layout in (page.get("screens") or {}).items():
        layout["intro"] = ready.get(f"intro:{name}", layout.get("intro", ""))
    for section in sections_of(page):
        section["title"] = ready.get(f"section:{option_key(section['title'])}", section["title"])
    for key in ("greeting", "goal", "forbidden", "style"):
        result[key] = ready.get(key, result[key])
    for field in result["fields"]:
        prefix = f"f:{field['key']}:"
        field["name"] = ready.get(f"{prefix}name", field["name"])
        field["hint"] = ready.get(f"{prefix}hint", field["hint"])
        if field["options"]:
            wanted = {o: ready[k] for o in field["options"] if (k := f"{prefix}o:{option_key(o)}") in ready}
            field["labels"] = _labels(field["options"], wanted)
    for process in result.get("processes") or []:
        for part in ("use", "fallback"):
            if part in process:
                process[part] = ready.get(f"p:{process['id']}:{part}", process[part])
    return result
