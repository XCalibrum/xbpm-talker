# SPDX-License-Identifier: Apache-2.0
"""Odsłuch kroku „Prezentuj” w przewodniku XBPM: zainstalowana paczka, udawany silnik mowy.

Uruchomienie jak w ``test_in_xbpm.py``. XBPM bez odsłuchu w przewodnikach: test jest pomijany.
"""

from __future__ import annotations

import base64
import io
import sys
import wave
from pathlib import Path
from typing import Any

import httpx
import pytest

guides = pytest.importorskip("modules.guides.service", reason="test działa tylko w środowisku XBPM")
if not hasattr(guides, "READ_ALOUD"):
    pytest.skip("ten XBPM nie ma odsłuchu w przewodnikach", allow_module_level=True)

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_in_xbpm import _fake_engines, _install  # noqa: E402


def _wav(samples: int = 100) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(1000)
        w.writeframes(b"\x01\x00" * samples)
    return out.getvalue()


async def _guide(client: Any) -> str:
    """Przewodnik z jednym krokiem z odsłuchem. Oddaje adres odsłuchu."""
    step = {
        "kind": "present",
        "title": "Poczta",
        "text": "<p>Tu ustawisz serwer. Port to 25.</p>",
        "route": "/settings",
        "listen": True,
    }
    made = await client.post("/api/guides", json={"name": "Start", "steps": [step]})
    assert made.status_code == 201, made.text
    body = made.json()
    return f"/api/guides/{body['id']}/steps/{body['steps'][0]['id']}/listen"


async def test_guide_step_is_read_aloud(client: Any, settings: Any, tmp_path: Path) -> None:
    router = await _install(client, settings, tmp_path)
    said: list[tuple[str, int, float]] = []
    _fake_engines(router, said)

    def load(_site: Path, _model: Path) -> Any:
        def synthesize(text: str, voice: int, speed: float, _language: str) -> bytes:
            said.append((text, voice, speed))
            return _wav()

        return synthesize

    router.speech._load_supertonic = load
    assert (await client.get("/api/guides/listen")).json() == {"installed": True}
    url = await _guide(client)
    # bez zainstalowanego modelu nie ma ikony
    assert (await client.get(url)).json() == {"available": False}

    assert (await client.post("/api/x/talker/components/supertonic")).status_code == 202
    await router.speech.wait()
    assert (await client.get(url)).json() == {"available": True}

    response = await client.post(url)
    assert response.status_code == 200, response.text
    assert [s[0] for s in said] == ["Poczta.", "Tu ustawisz serwer.", "Port to dwadzieścia pięć."]
    with wave.open(io.BytesIO(base64.b64decode(response.json()["audio"]))) as w:
        # trzy nagrania po 100 próbek i dwie przerwy po ćwierć sekundy
        assert w.getnframes() == 3 * 100 + 2 * 250

    await client.post(url)
    assert len(said) == 3  # drugi raz to samo nagranie


async def test_no_icon_when_speech_server_is_down(client: Any, settings: Any, tmp_path: Path) -> None:
    router = await _install(client, settings, tmp_path)

    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("nie ma", request=request)

    router.speech.transport = httpx.MockTransport(refuse)
    router.speech.server_url = lambda: "http://speech.invalid"
    url = await _guide(client)
    assert (await client.get(url)).json() == {"available": False}
    assert (await client.post(url)).status_code == 502
