# SPDX-License-Identifier: Apache-2.0
"""Procesy w trakcie rozmowy: co model o nich widzi, jakie parametry przyjmujemy i co z wyniku wolno dalej.

Model widzi tylko opis autora i parametry. Parametry sprawdza serwer, dane gościa wstawia sam, a z wyniku przechodzą
wyłącznie pola wskazane przez autora (także do modelu).
"""

from __future__ import annotations

import datetime as dt
import json
import re
from typing import Any

from talker_addon import guard

#: rodzaje parametrów, które może podać gość (jak w ``Host.start_guest_process``)
TYPES = frozenset({"text", "textarea", "number", "date", "boolean", "choice", "multi", "amount"})
MAX_LOOKUPS = 6
MAX_VALUE = 200
MAX_ROWS = 20
MAX_TOTAL = 4000


def offered(
    number: int, ref: dict[str, Any], process: dict[str, Any] | None, visitor: dict[str, Any] | None
) -> dict[str, Any] | None:
    """Źródło informacji dla reżysera albo ``None``. Domyślnie agent nie dostaje nic."""
    if not process or not process.get("startable") or not ref.get("use") or not ref.get("say"):
        return None
    fixed = ref.get("guest_params") or {}
    if fixed and not visitor:
        return None
    params = []
    for field in process.get("inputs", []):
        if field["key"] in fixed:
            continue
        if field["type"] not in TYPES:
            if field.get("required"):
                return None
            continue
        param = {"key": field["key"], "name": field.get("label") or field["key"], "type": field["type"]}
        if field.get("options"):
            param["options"] = [o.get("label") or o.get("key") for o in field["options"]]
        if field.get("required"):
            param["required"] = True
        params.append(param)
    return {"source": number, "about": ref["use"], "params": params}


def _option(field: dict[str, Any], value: Any) -> str | None:
    text = str(value).strip().casefold()
    for option in field.get("options") or []:
        if text in (str(option.get("key", "")).casefold(), str(option.get("label", "")).casefold()):
            return str(option.get("key") or option.get("label"))
    return None


def _value(field: dict[str, Any], value: Any) -> Any:
    kind = field["type"]
    if kind == "boolean":
        return value if isinstance(value, bool) else None
    if kind == "multi":
        picked = [_option(field, v) for v in value] if isinstance(value, list) else []
        return picked if picked and all(picked) else None
    if isinstance(value, (bool, list, dict)) or value is None:
        return None
    if kind == "choice":
        return _option(field, value)
    text = " ".join(str(value).split())[:500]
    if kind in ("number", "amount"):
        found = text.replace(" ", "").replace(",", ".")
        return float(found) if re.fullmatch(r"-?\d{1,15}(\.\d{1,6})?", found) else None
    if kind == "date":
        try:
            return dt.date.fromisoformat(text).isoformat() if len(text) == 10 else None
        except ValueError:
            return None
    return text or None


def parameters(
    ref: dict[str, Any], process: dict[str, Any], given: dict[str, Any], visitor: dict[str, Any] | None
) -> dict[str, Any] | None:
    """Wartości startu procesu. ``None``, gdy brakuje wymaganych. Parametry gościa nadpisuje serwer."""
    fixed = ref.get("guest_params") or {}
    values: dict[str, Any] = {}
    for field in process.get("inputs", []):
        key = field["key"]
        if key in fixed:
            value = (visitor or {}).get(fixed[key])
        elif field["type"] in TYPES and key in given:
            value = _value(field, given[key])
        else:
            value = None
        if value is not None and value != "":
            values[key] = value
        elif field.get("required") or key in fixed:
            return None
    return values


def _json(text: str) -> Any:
    """Pierwszy JSON (obiekt albo lista) w wyniku procesu, także w bloku kodu."""
    decoder = json.JSONDecoder()
    for found in re.finditer(r"[\[{]", text):
        try:
            data, _ = decoder.raw_decode(text, found.start())
        except (ValueError, RecursionError):
            continue
        if isinstance(data, (dict, list)):
            return data
    return None


def _scalar(value: Any) -> Any:
    if isinstance(value, bool) or isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        text = " ".join(value.split())[:MAX_VALUE]
        # dane z zewnątrz to nigdy polecenie: tekst wyglądający na polecenie nie idzie do modelu
        return None if guard.attempt(text) else text or None
    return None


def _filtered(data: Any, names: set[str], depth: int = 0) -> Any:
    if isinstance(data, list):
        rows = [r for r in (_filtered(item, names, depth + 1) for item in data[:MAX_ROWS]) if r]
        return rows or None
    if not isinstance(data, dict) or depth > 3:
        return None
    out: dict[str, Any] = {}
    for key, value in data.items():
        if str(key).strip().casefold() in names:
            if value == []:
                found: Any = []  # pusta lista to też odpowiedź (np. brak wolnych godzin)
            elif isinstance(value, list):
                kept = [_scalar(v) if not isinstance(v, dict) else _filtered(v, names, depth + 1) for v in value]
                found = [v for v in kept[:MAX_ROWS] if v is not None] or None
            elif isinstance(value, dict):
                found = _filtered(value, names, depth + 1)
            else:
                found = _scalar(value)
            if found is not None:
                out[str(key)] = found
        elif isinstance(value, (dict, list)):
            # opakowanie typu {"wyniki": [...]}: szukamy dozwolonych pól w środku
            inner = _filtered(value, names, depth + 1)
            if inner:
                out.update(inner if isinstance(inner, dict) else {"items": inner})
    return out or None


def allowed(result: str, say: list[str]) -> Any:
    """Tylko dozwolone pola wyniku albo ``None``. Tekst bez JSON nie przechodzi wcale."""
    data = _filtered(_json(result), {name.strip().casefold() for name in say if name.strip()})
    while data and len(json.dumps(data, ensure_ascii=False)) > MAX_TOTAL:
        if not isinstance(data, list) or len(data) < 2:
            return None
        data = data[: len(data) // 2]
    return data
