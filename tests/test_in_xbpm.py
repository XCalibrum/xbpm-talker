# SPDX-License-Identifier: Apache-2.0
"""Dodatek w XBPM: instalacja paczki, rozmowy, uprawnienia, ustawienia, odsłuch z udawanym silnikiem.

Uruchomienie z katalogu ``backend`` XBPM, po ``npm run pack`` tutaj:
``.venv/Scripts/python -m pytest ../../xbpm-talker/tests -c pyproject.toml --rootdir=. -p tests.fixtures``
"""

from __future__ import annotations

import base64
import tarfile
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("modules.addons", reason="test działa tylko w środowisku XBPM")

PACKAGE = Path(__file__).resolve().parents[1] / "dist" / "xbpm-talker.zip"


async def _install(client: Any, settings: Any, tmp_path: Path) -> Any:
    settings.data_dir = str(tmp_path / "var")
    response = await client.post("/api/addons/upload", content=PACKAGE.read_bytes())
    assert response.status_code == 200, response.text
    assert response.json()["menu"]["label"] == "Talker"
    return client._transport.app.state.addons.load("talker").router


def _fake_engines(router: Any, said: list[tuple[str, int, float]]) -> None:
    speech = router.speech

    def pip(site: Path, packages: tuple[str, ...], _wheels: Path) -> None:
        site.mkdir(parents=True, exist_ok=True)

    def download(_url: str, target: Path, _sha: str) -> None:
        source = target.parent / "model-src"
        source.mkdir()
        (source / "voice.bin").write_bytes(b"x")
        with tarfile.open(target, "w:bz2") as packed:
            packed.add(source, "sherpa-onnx-supertonic-3-tts-int8-2026-05-11")

    def load(_site: Path, _model: Path) -> Any:
        def synthesize(text: str, voice: int, speed: float, language: str) -> bytes:
            said.append((text, voice, speed))
            return b"RIFF-udawane"

        return synthesize

    speech._pip, speech._download, speech._load_supertonic = pip, download, load


def _body(**extra: Any) -> dict[str, Any]:
    return {
        "name": "Umawianie wizyt",
        "goal": "Umów wizytę.",
        "fields": [
            {"name": "Imię i nazwisko", "required": True},
            {"name": "Termin", "type": "date"},
            {"name": "Imię i nazwisko"},
        ],
        "greeting": "Dzień dobry, mamy wolny termin o 9:30.",
        **extra,
    }


async def test_conversations_crud(client: Any, settings: Any, tmp_path: Path) -> None:
    await _install(client, settings, tmp_path)
    created = await client.post("/api/x/talker/conversations", json=_body())
    assert created.status_code == 201, created.text
    ident = created.json()["id"]
    assert [f["key"] for f in created.json()["fields"]] == ["imie_i_nazwisko", "termin", "imie_i_nazwisko_2"]

    listed = (await client.get("/api/x/talker/conversations?q=wizyt")).json()
    assert listed["total"] == 1
    assert listed["items"][0]["language"] == "pl"

    renamed = created.json()["fields"]
    renamed[0]["name"] = "Klient"
    changed = await client.put(f"/api/x/talker/conversations/{ident}", json=_body(name="Wizyty", fields=renamed))
    assert changed.status_code == 200, changed.text
    assert changed.json()["fields"][0]["key"] == "imie_i_nazwisko"  # klucz nie zmienia się z nazwą

    share = await client.get(f"/api/sharing/x.talker.conversation/{ident}")
    assert share.status_code == 200, share.text

    assert (await client.delete(f"/api/x/talker/conversations/{ident}")).status_code == 204
    assert (await client.get(f"/api/x/talker/conversations/{ident}")).status_code == 404


@pytest.mark.parametrize(
    "bad",
    [
        {"name": ""},
        {"voice": "obcy:1"},
        {"language": "de"},
        {"language": "en", "voice": "piper:pl_PL-gosia-medium"},
        {"fields": [{"name": "Wybór", "type": "choice", "options": ["jedna"]}]},
        {"processes": [{"id": "nie-ma-takiego"}]},
        {"limits": {"max_minutes": 1000}},
    ],
)
async def test_bad_conversation_is_refused(client: Any, settings: Any, tmp_path: Path, bad: dict[str, Any]) -> None:
    await _install(client, settings, tmp_path)
    response = await client.post("/api/x/talker/conversations", json=_body(**bad))
    assert response.status_code == 422, response.text


async def test_preview_reads_numbers_as_words(client: Any, settings: Any, tmp_path: Path) -> None:
    router = await _install(client, settings, tmp_path)
    said: list[tuple[str, int, float]] = []
    _fake_engines(router, said)

    missing = await client.post("/api/x/talker/preview", json={"text": "o 9:30"})
    assert missing.status_code == 409
    assert "nie jest zainstalowany" in missing.json()["error"]["message"]

    assert (await client.post("/api/x/talker/components/supertonic")).status_code == 202
    await router.speech.wait()
    status = (await client.get("/api/x/talker/settings")).json()["components"]
    assert status[0] == {**status[0], "id": "supertonic", "installed": True, "error": ""}

    greeting = "Dzień dobry, wizyta 5 stycznia o 9:30 kosztuje 150 zł."
    words = "Dzień dobry, wizyta piątego stycznia o dziewiątej trzydzieści kosztuje sto pięćdziesiąt złotych."
    assert (await client.post("/api/x/talker/spoken", json={"text": greeting})).json()["text"] == words
    played = await client.post("/api/x/talker/preview", json={"text": greeting, "voice": "supertonic:2"})
    assert played.status_code == 200, played.text
    assert played.json()["spoken"] == words
    assert base64.b64decode(played.json()["audio"]) == b"RIFF-udawane"
    assert said == [(words, 2, 1.0)]  # do silnika nie trafiła żadna cyfra

    # głos i wariant godziny z ustawień
    saved = (await client.get("/api/x/talker/settings")).json()
    keep = ("mode", "voice", "hour_style", "openai", "piper", "director", "limits")
    new = {**{k: saved[k] for k in keep}, "voice": "supertonic:4", "hour_style": "potocznie"}
    assert (await client.put("/api/x/talker/settings", json=new)).status_code == 200
    await client.post("/api/x/talker/preview", json={"text": "o 9:30"})
    assert said[-1] == ("o wpół do dziesiątej", 4, 1.0)

    assert (await client.delete("/api/x/talker/components/supertonic")).status_code == 200
    assert not router.speech.installed("supertonic")


async def test_settings_are_checked(client: Any, settings: Any, tmp_path: Path) -> None:
    await _install(client, settings, tmp_path)
    current = (await client.get("/api/x/talker/settings")).json()
    assert current["mode"] == "local"
    assert current["voice"] == "supertonic:7"
    assert current["limits"]["max_minutes"] == 10
    keep = ("mode", "voice", "hour_style", "openai", "piper", "director", "limits")
    base = {k: current[k] for k in keep}
    for bad in (
        {"piper": {"source": "server", "url": "file:///etc/passwd"}},
        {"piper": {"source": "server", "url": "http://user:haslo@serwer"}},
        {"openai": {"credential_id": "nie-ma", "model": "", "voice": ""}},
        {"director": {"runtime": "bash", "model": ""}},
    ):
        response = await client.put("/api/x/talker/settings", json={**base, **bad})
        assert response.status_code in (404, 422), (bad, response.text)


async def test_openai_credential(client: Any, settings: Any, tmp_path: Path) -> None:
    await _install(client, settings, tmp_path)
    key = await client.post(
        "/api/credentials", json={"name": "OpenAI", "kind": "api_key", "secret": {"value": "sk-zmyslony"}}
    )
    assert key.status_code == 201, key.text
    current = (await client.get("/api/x/talker/settings")).json()
    keep = ("mode", "voice", "hour_style", "openai", "piper", "director", "limits")
    body = {**{k: current[k] for k in keep}, "openai": {"credential_id": key.json()["id"], "model": "", "voice": ""}}
    saved = await client.put("/api/x/talker/settings", json=body)
    assert saved.status_code == 200, saved.text
    assert saved.json()["credential_name"] == "OpenAI"
    assert "sk-zmyslony" not in saved.text
    options = (await client.get("/api/x/talker/credential-options")).json()
    assert [c["name"] for c in options["items"]] == ["OpenAI"]


async def test_piper_own_server(client: Any, settings: Any, tmp_path: Path) -> None:
    """Własny serwer: udawany serwer HTTP dostaje tekst słowami."""
    import json
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    received: list[dict[str, Any]] = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_: Any) -> None:
            pass

        def _send(self, body: bytes) -> None:
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            self._send(b'{"pl_PL-gosia-medium": {}}')

        def do_POST(self) -> None:
            received.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self._send(b"RIFF-piper")

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        await _install(client, settings, tmp_path)
        current = (await client.get("/api/x/talker/settings")).json()
        keep = ("mode", "voice", "hour_style", "openai", "piper", "director", "limits")
        body = {k: current[k] for k in keep}
        body["piper"] = {"source": "server", "url": f"http://127.0.0.1:{server.server_port}"}
        assert (await client.put("/api/x/talker/settings", json=body)).status_code == 200
        checked = await client.post("/api/x/talker/piper/check")
        assert checked.json() == {"voices": ["pl_PL-gosia-medium"]}, checked.text
        played = await client.post(
            "/api/x/talker/preview", json={"text": "Dopłata 2 zł.", "voice": "piper:pl_PL-gosia-medium"}
        )
        assert played.status_code == 200, played.text
        assert received == [{"text": "Dopłata dwa złote.", "voice": "pl_PL-gosia-medium", "length_scale": 1.0}]
    finally:
        server.shutdown()
        server.server_close()


async def test_other_people_see_only_what_is_shared(
    client: Any, container: Any, settings: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from modules import identity
    from modules.identity import deps

    await _install(client, settings, tmp_path)
    ident = (await client.post("/api/x/talker/conversations", json=_body())).json()["id"]
    user = await client.post("/api/users", json={"username": "audytor", "roles": ["auditor"]})
    assert user.status_code == 201, user.text
    other = user.json()["id"]

    async def as_other(s: Any, *_: Any) -> Any:
        row = await s.get(identity.User, other)
        principal = await identity.principal_for(s, row)
        object.__setattr__(principal, "must_change_password", False)
        return principal

    async def login(on: bool) -> None:
        monkeypatch.setattr(container.settings, "auth_enabled", on)

    monkeypatch.setattr(deps.sessions, "authenticate", as_other)
    await login(True)
    # samo udostępnienie nie wystarcza: bez talker.view dodatek jest zamknięty
    assert (await client.get("/api/x/talker/conversations")).status_code == 403
    await login(False)
    role = await client.post("/api/roles", json={"name": "Podgląd rozmów", "permissions": ["talker.view"]})
    assert role.status_code == 201, role.text
    await client.put(f"/api/users/{other}/roles", json={"roles": ["auditor", role.json()["role"]]})
    await login(True)
    assert (await client.get("/api/x/talker/conversations")).json()["total"] == 0
    assert (await client.get(f"/api/x/talker/conversations/{ident}")).status_code == 404
    for method, path, body in (
        ("POST", "/api/x/talker/conversations", _body()),
        ("PUT", f"/api/x/talker/conversations/{ident}", _body()),
        ("POST", "/api/x/talker/preview", {"text": "test"}),
        ("GET", "/api/x/talker/settings", None),
        ("GET", "/api/x/talker/process-options", None),
        ("POST", "/api/x/talker/components/supertonic", None),
        ("POST", "/api/x/talker/piper/check", None),
    ):
        response = await client.request(method, path, json=body)
        assert response.status_code == 403, (method, path, response.text)

    await login(False)
    shared = await client.put(f"/api/sharing/x.talker.conversation/{ident}/users", json={"user_ids": [other]})
    assert shared.status_code == 200, shared.text
    await login(True)
    seen = (await client.get(f"/api/x/talker/conversations/{ident}")).json()
    assert seen["name"] == "Umawianie wizyt" and seen["can_edit"] is False
    assert (await client.delete(f"/api/x/talker/conversations/{ident}")).status_code == 403


def test_addon_code_does_not_import_piper() -> None:
    sources = (Path(__file__).resolve().parents[1] / "python").rglob("*.py")
    text = "\n".join(p.read_text(encoding="utf-8") for p in sources)
    assert "import piper" not in text and "from piper" not in text
