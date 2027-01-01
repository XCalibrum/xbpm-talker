# SPDX-License-Identifier: Apache-2.0
"""Talker z serwerem mowy z repozytorium xbpm-voice (``server/app.py``, udawane modele).

Uruchomienie jak w ``test_in_xbpm.py``. Bez sąsiedniego katalogu ``xbpm-voice`` test jest pomijany.
"""

from __future__ import annotations

import importlib.util
import io
import sys
import tarfile
import wave
from pathlib import Path
from typing import Any

import httpx
import pytest

pytest.importorskip("modules.addons", reason="test działa tylko w środowisku XBPM")

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_talk_in_xbpm import setup  # noqa: E402

VOICE = Path(__file__).resolve().parents[2] / "xbpm-voice"
PACKAGE = Path(__file__).resolve().parents[1] / "dist" / "xbpm-talker.zip"


def _wav() -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16_000)
        w.writeframes(b"\x00\x01" * 1600)
    return out.getvalue()


def _speech_server(root: Path, said: list[tuple[str, int, str]]) -> tuple[Any, Any, Any]:
    sys.path += [str(VOICE / "python"), str(VOICE / "server")]
    spec = importlib.util.spec_from_file_location("voice_server", VOICE / "server" / "app.py")
    assert spec and spec.loader
    server = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(server)
    from tts import MODEL
    from voice_addon.service import Voice

    def download(_url: str, target: Path, _sha: str) -> None:
        source = target.parent / "src"
        source.mkdir()
        (source / "voice.bin").write_bytes(b"x")
        with tarfile.open(target, "w:bz2") as packed:
            packed.add(source, MODEL)

    def synthesizer(_model: Path) -> Any:
        def speak(text: str, voice: int, _speed: float, language: str) -> bytes:
            said.append((text, voice, language))
            return b"RIFF-z-serwera-mowy"

        return speak

    def recognizer(_site: Path, model_dir: Path, _model: object) -> Any:
        model_dir.mkdir(parents=True, exist_ok=True)
        return lambda _frames, language: f"słyszę {language}"

    voice = Voice(root / "asr", install=lambda _site, _packages: None, load=recognizer)
    tts = server.Tts(root / "tts", download=download, load=synthesizer)
    return server.create_app(voice, "t" * 32, tts), voice, tts


@pytest.mark.skipif(not (VOICE / "server" / "tts.py").is_file(), reason="brak serwera mowy z xbpm-voice")
async def test_speech_server(client: Any, settings: Any, tmp_path: Path) -> None:
    settings.data_dir = str(tmp_path / "var")
    assert (await client.post("/api/addons/upload", content=PACKAGE.read_bytes())).status_code == 200
    router = client._transport.app.state.addons.load("talker").router
    said: list[tuple[str, int, str]] = []
    app, voice, tts = _speech_server(tmp_path / "speech", said)
    router.speech.transport = httpx.ASGITransport(app=app)

    current = (await client.get("/api/x/talker/settings")).json()
    body = {k: current[k] for k in ("mode", "voice", "hour_style", "openai", "piper", "director", "limits")}

    async def save(url: str, credential_id: str = "") -> Any:
        body["speech"] = {"url": url, "credential_id": credential_id}
        return await client.put("/api/x/talker/settings", json=body)

    assert (await save("ftp://speech")).status_code == 422
    # bez tokenu serwer mowy odmawia, ale XBPM nie odpowiada 401
    component = (await save("http://speech:8765/")).json()["components"][0]
    assert component["remote"] is True and component["installed"] is False and "token" in component["error"]
    assert (await client.post("/api/x/talker/components/supertonic")).status_code == 502

    created = await client.post(
        "/api/credentials", json={"name": "Mowa", "kind": "bearer", "secret": {"token": "t" * 32}}
    )
    credential = created.json()["id"]
    saved = (await save("http://speech:8765", credential)).json()
    assert saved["speech_credential_name"] == "Mowa"
    assert (await client.delete(f"/api/credentials/{credential}")).status_code == 409

    for component_id in ("supertonic", "parakeet"):
        assert (await client.post(f"/api/x/talker/components/{component_id}")).status_code == 202
    await tts.wait()
    await voice.wait()
    components = (await client.get("/api/x/talker/settings")).json()["components"]
    assert [(c["id"], c["installed"], c["remote"]) for c in components[:2]] == [
        ("supertonic", True, True),
        ("parakeet", True, True),
    ]
    assert (await client.delete("/api/x/talker/components/parakeet")).status_code == 409

    preview = await client.post("/api/x/talker/preview", json={"text": "Mam 2 koty.", "voice": "supertonic:3"})
    assert preview.status_code == 200, preview.text
    assert said == [("Mam dwa koty.", 3, "pl")]
    assert await router.speech.hear(_wav(), "en") == "słyszę en"
    assert not router.speech.installed("supertonic") and not router.speech.installed("parakeet")

    # po wyczyszczeniu adresu znów serwer XBPM
    assert (await save("")).json()["components"][0]["remote"] is False


async def test_speech_server_down(client: Any, settings: Any, tmp_path: Path, monkeypatch: Any) -> None:
    """Serwer mowy milknie: strona mówi, że rozmowa jest niedostępna, usługa czeka, a potem wszystko wraca."""
    _, ident, token = await setup(client, settings, tmp_path, page={"title": "Wizyta", "off_title": "Przerwa"})
    router = client._transport.app.state.addons.load("talker").router
    up = True

    def answer(request: httpx.Request) -> httpx.Response:
        if not up:
            raise httpx.ConnectError("brak", request=request)
        return httpx.Response(200, json={"installed": True, "installing": False})

    router.speech.transport = httpx.MockTransport(answer)
    router.speech.server_url = lambda: "http://speech:8765"
    router.speech.health_seconds = 0
    monkeypatch.setattr(sys.modules["talker_addon.journal"], "POLL_SECONDS", 0.01)

    base = f"/api/public-x/talker/{token}"
    owner = router.store.conversation(ident)["owner_id"]
    source = {"id": "s", "since": 0, "conversation_id": ident, "interrupted": False, "by": owner}
    events = router.trigger_stream(source)
    assert await anext(events) is None
    assert (await client.get(base)).json()["available"] is True

    up = False
    info = (await client.get(base)).json()
    assert info["available"] is False and info["look"]["off_title"] == "Przerwa"
    assert (await client.post(f"{base}/start", json={"consent": True})).status_code == 409
    assert (await client.get(f"/api/x/talker/conversations/{ident}")).json()["problems"] == ["server"]
    assert "nie odpowiada" in (await anext(events))["_waiting"]

    up = True
    assert await anext(events) is None
    assert (await client.get(base)).json()["available"] is True
    await events.aclose()
