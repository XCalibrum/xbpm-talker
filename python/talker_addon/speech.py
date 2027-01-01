# SPDX-License-Identifier: Apache-2.0
"""Głos i słuch trybu lokalnego: instalacja na żądanie i synteza mowy.

- Supertonic 3 (10 głosów) przez ``sherpa-onnx``, w procesie XBPM.
- Parakeet TDT 0.6B v3 przez ``onnx-asr``, w procesie XBPM (słuchanie, polski i angielski).
- Piper (GPL) jako osobny program: serwer HTTP instalowany przyciskiem i uruchamiany przez dodatek albo własny serwer
  pod podanym adresem. Dodatek go nie importuje i nie ma go w paczce.

Wszystko trafia do katalogu danych dodatku. Bez Internetu: paczki ``*.whl`` w ``offline/wheels`` i archiwum modelu
w ``offline``.

Supertonic i Parakeet mogą zamiast tego działać na serwerze mowy w sieci (katalog ``server`` w xbpm-voice): XBPM
pośredniczy, token serwera mowy nie wychodzi poza XBPM.

Do syntezy prowadzi tylko ``Speech.say``, a ono zawsze najpierw zapisuje liczby słowami.
"""

from __future__ import annotations

import asyncio
import atexit
import hashlib
import importlib
import io
import json
import logging
import os
import shutil
import subprocess
import sys
import tarfile
import time
import wave
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import httpx
from app.core.errors import DomainError

from talker_addon.spoken import spoken

log = logging.getLogger("abpm.talker")

SUPERTONIC_VOICES = 10
PIPER_VOICES = ("pl_PL-gosia-medium", "pl_PL-darkman-medium", "pl_PL-mc_speech-medium")
DEFAULT_VOICE = "supertonic:7"
VOICES = tuple(f"supertonic:{i}" for i in range(SUPERTONIC_VOICES)) + tuple(f"piper:{v}" for v in PIPER_VOICES)
#: głosy żeńskie, pozostałe są męskie: od tego zależą formy, w których agent mówi o sobie
FEMALE_VOICES = frozenset({*(f"supertonic:{i}" for i in range(5)), "piper:pl_PL-gosia-medium"})

SUPERTONIC_MODEL = "sherpa-onnx-supertonic-3-tts-int8-2026-05-11"
SUPERTONIC_URL = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/{SUPERTONIC_MODEL}.tar.bz2"
SUPERTONIC_SHA256 = "82fa96f91c4ef8abaae3a14a3f4153facf88bed821d1f7331cec2700f432c427"
SUPERTONIC_STEPS = 8
PARAKEET_MODEL = "nemo-parakeet-tdt-0.6b-v3"

SHERPA_PACKAGES = ("sherpa-onnx==2.0.4", "numpy")
ASR_PACKAGES = ("onnx-asr[cpu,hub]==0.13.0",)
PIPER_PACKAGES = ("piper-tts[http]==1.9.3",)

#: id: (etykieta, ile pobiera się w MB)
COMPONENTS = {
    "supertonic": ("Supertonic 3 (OpenRAIL-M)", 200),
    "parakeet": ("NVIDIA Parakeet TDT 0.6B v3 (CC BY 4.0)", 800),
    "piper": ("Piper (GPL-3.0, osobny program)", 300),
}
PIPER_PORT = 5710
MAX_AUDIO = 25 * 1024 * 1024
#: tyle sekund pamiętamy, czy serwer mowy odpowiada (strona i usługi wyzwalające pytają często)
HEALTH_SECONDS = 10.0
#: składniki, które działają też na serwerze mowy
REMOTE = ("supertonic", "parakeet")


def _fail(code: str, message: str, status: int = 422) -> DomainError:
    return DomainError(f"talker.{code}", message, status_code=status)


def _pip(target: Path, packages: tuple[str, ...], wheels: Path) -> None:
    local = ["--no-index", "--find-links", str(wheels)] if any(wheels.glob("*.whl")) else []
    done = subprocess.run(  # noqa: S603 - stałe argumenty, żadnych danych od użytkownika
        [sys.executable, "-m", "pip", "install", "--upgrade", "--target", str(target), *local, *packages],
        capture_output=True,
        text=True,
        errors="replace",
        timeout=1800,
    )
    if done.returncode:
        log.error("Instalacja bibliotek Talkera nieudana: %s", done.stderr[-4000:])
        raise _fail("pip", "Nie udało się zainstalować bibliotek (szczegóły w logu serwera).")


def _download(url: str, target: Path, sha256: str) -> None:
    digest = hashlib.sha256()
    with httpx.stream("GET", url, follow_redirects=True, timeout=120) as response:
        response.raise_for_status()
        with target.open("wb") as out:
            for chunk in response.iter_bytes(1 << 20):
                digest.update(chunk)
                out.write(chunk)
    if digest.hexdigest() != sha256:
        target.unlink(missing_ok=True)
        raise _fail("checksum", "Pobrany model jest uszkodzony albo inny niż oczekiwany. Spróbuj ponownie.")


def _use(site: Path) -> None:
    if str(site) not in sys.path:
        sys.path.append(str(site))  # na końcu: biblioteki aplikacji mają pierwszeństwo
        importlib.invalidate_caches()


def _reason(data: bytes) -> str:
    """Komunikat serwera mowy, a gdy go nie ma, ogólny."""
    try:
        return str(json.loads(data)["error"]["message"])[:300]
    except (ValueError, KeyError, TypeError):
        return "Serwer mowy zwrócił błąd."


def wav_bytes(samples: Any, rate: int) -> bytes:
    numpy = importlib.import_module("numpy")
    pcm = (numpy.clip(numpy.asarray(samples, dtype="float32"), -1.0, 1.0) * 32767).astype("<i2")
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())
    return out.getvalue()


Synthesizer = Callable[[str, int, float, str], bytes]
#: (surowy dźwięk 16 kHz mono 16 bit, język) -> tekst
Recognizer = Callable[[bytes, str], str]
HEAR_RATE = 16_000
MAX_HEAR_SECONDS = 30
MAX_HEAR_BYTES = 44 + MAX_HEAR_SECONDS * HEAR_RATE * 2 + 4096


def _load_supertonic(site: Path, model: Path) -> Synthesizer:
    _use(site)
    sherpa = importlib.import_module("sherpa_onnx")
    config = sherpa.OfflineTtsConfig(
        model=sherpa.OfflineTtsModelConfig(
            supertonic=sherpa.OfflineTtsSupertonicModelConfig(
                duration_predictor=str(model / "duration_predictor.int8.onnx"),
                text_encoder=str(model / "text_encoder.int8.onnx"),
                vector_estimator=str(model / "vector_estimator.int8.onnx"),
                vocoder=str(model / "vocoder.int8.onnx"),
                tts_json=str(model / "tts.json"),
                unicode_indexer=str(model / "unicode_indexer.bin"),
                voice_style=str(model / "voice.bin"),
            ),
            num_threads=4,
            provider="cpu",
        )
    )
    engine = sherpa.OfflineTts(config)

    def synthesize(text: str, voice: int, speed: float, language: str) -> bytes:
        options = sherpa.GenerationConfig()
        options.sid = voice
        options.speed = speed
        options.num_steps = SUPERTONIC_STEPS
        options.extra = {"lang": language}
        audio = engine.generate(text, options)
        if not len(audio.samples):
            raise _fail("synthesis", "Nie udało się wygenerować głosu (szczegóły w logu serwera).", 502)
        return wav_bytes(audio.samples, audio.sample_rate)

    return synthesize


def _load_parakeet(site: Path, model: Path) -> Any:
    """Wczytuje model, a gdy katalogu jeszcze nie ma, pobiera go."""
    _use(site)
    onnx_asr = importlib.import_module("onnx_asr")
    loaded = onnx_asr.load_model(PARAKEET_MODEL, model, quantization="int8")
    numpy = importlib.import_module("numpy")

    def recognize(frames: bytes, language: str) -> str:
        samples = numpy.frombuffer(frames, dtype="<i2").astype("float32") / 32768.0
        return str(loaded.recognize(samples, sample_rate=HEAR_RATE, language=language))

    return recognize


def wav_frames(data: bytes) -> bytes:
    """Próbki z pliku WAV od przeglądarki: tylko 16 kHz, mono, 16 bit, najwyżej ``MAX_HEAR_SECONDS``."""
    bad = _fail("audio", "Nie udało się odczytać nagrania.")
    try:
        with wave.open(io.BytesIO(data)) as w:
            if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (1, 2, HEAR_RATE):
                raise bad
            frames = w.readframes(MAX_HEAR_SECONDS * HEAR_RATE + 1)
    except (wave.Error, EOFError):
        raise bad from None
    if len(frames) > MAX_HEAR_SECONDS * HEAR_RATE * 2:
        raise _fail("audio", "Wypowiedź jest za długa.")
    return frames


async def _no_token() -> str:
    return ""


class Speech:
    def __init__(
        self,
        root: Path,
        *,
        pip: Callable[[Path, tuple[str, ...], Path], None] = _pip,
        download: Callable[[str, Path, str], None] = _download,
        load_supertonic: Callable[[Path, Path], Synthesizer] = _load_supertonic,
        load_parakeet: Callable[[Path, Path], Recognizer] = _load_parakeet,
    ) -> None:
        self.root = root
        #: adres serwera mowy (pusty: wszystko na serwerze XBPM) i token do niego, ustawia ``api``
        self.server_url: Callable[[], str] = lambda: ""
        self.server_token: Callable[[], Awaitable[str]] = _no_token
        self.transport: httpx.AsyncBaseTransport | None = None  # testy
        self.health_seconds = HEALTH_SECONDS
        self._health: dict[tuple[str, ...], tuple[float, str]] = {}
        self._health_lock = asyncio.Lock()
        self.offline = root / "offline"
        self.voices_dir = root / "piper-voices"
        self._pip = pip
        self._download = download
        self._load_supertonic = load_supertonic
        self._load_parakeet = load_parakeet
        self._supertonic: Synthesizer | None = None
        self._recognizer: Recognizer | None = None
        self._ear = asyncio.Lock()
        self._jobs: dict[str, asyncio.Task[None]] = {}
        self._errors: dict[str, str] = {}
        self._lock = asyncio.Lock()
        self._server: subprocess.Popen[bytes] | None = None
        self._server_lock = asyncio.Lock()
        self.port = PIPER_PORT
        atexit.register(self.stop)

    # ------------------------------------------------------------ instalacja

    def installed(self, component: str) -> bool:
        return (self.root / f"{component}.installed").is_file()

    def remote(self, component: str) -> bool:
        return component in REMOTE and bool(self.server_url())

    def available(self, component: str) -> bool:
        """Czy da się z niego korzystać. Serwera mowy nie odpytujemy przy każdej stronie: o braku powie błąd."""
        return self.remote(component) or self.installed(component)

    def installing(self, component: str) -> bool:
        job = self._jobs.get(component)
        return job is not None and not job.done()

    def status(self) -> list[dict[str, Any]]:
        return [
            {
                "id": key,
                "label": label,
                "download_mb": mb,
                "installed": self.installed(key),
                "installing": self.installing(key),
                "error": self._errors.get(key, ""),
            }
            for key, (label, mb) in COMPONENTS.items()
        ]

    def _known(self, component: str) -> None:
        if component not in COMPONENTS:
            raise _fail("component", "Nie ma takiego składnika.")
        if self.installing(component):
            raise _fail("busy", "Instalacja jeszcze trwa.", 409)

    async def _call(self, method: str, path: str, *, timeout: float, **kwargs: Any) -> httpx.Response:
        """Żądanie do serwera mowy."""
        token = await self.server_token()
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        headers.update(kwargs.pop("headers", {}))
        url = self.server_url().rstrip("/") + path
        try:
            async with httpx.AsyncClient(
                timeout=timeout, trust_env=False, follow_redirects=False, transport=self.transport
            ) as client:
                async with client.stream(method, url, headers=headers, **kwargs) as response:
                    data = bytearray()
                    async for chunk in response.aiter_bytes():
                        data += chunk
                        if len(data) > MAX_AUDIO:
                            raise _fail("server", "Serwer mowy zwrócił za dużo danych.", 502)
        except httpx.HTTPError:
            self._health.clear()  # następne pytanie o stan sprawdzi serwer od nowa
            log.warning("Serwer mowy nie odpowiada", exc_info=True)
            raise _fail("server", "Serwer mowy nie odpowiada.", 502) from None
        if response.status_code == 401:  # nie przekazujemy 401: przeglądarka wylogowałaby użytkownika
            raise _fail("server_auth", "Serwer mowy odrzucił token.", 502)
        if response.status_code == 404:
            raise _fail("server", "Serwer mowy jest za stary albo adres jest zły. Zbuduj jego obraz na nowo.", 502)
        if not response.is_success:
            raise _fail("server", _reason(bytes(data)), 502)
        return httpx.Response(response.status_code, content=bytes(data))

    async def _remote_state(self, component: str) -> dict[str, Any]:
        try:
            found = (await self._call("GET", "/tts" if component == "supertonic" else "/status", timeout=5)).json()
            return {
                "installed": bool(found["installed"]),
                "installing": bool(found["installing"]),
                "error": str(found.get("error") or ""),
            }
        except DomainError as exc:
            return {"installed": False, "installing": False, "error": exc.message}
        except (ValueError, KeyError, TypeError):
            return {"installed": False, "installing": False, "error": "Serwer mowy zwrócił błąd."}

    async def overview(self) -> list[dict[str, Any]]:
        """``status`` ze stanem z serwera mowy, gdy jest ustawiony."""
        return [
            {**item, **await self._remote_state(item["id"]), "remote": True}
            if self.remote(item["id"])
            else {**item, "remote": False}
            for item in self.status()
        ]

    async def install(self, component: str) -> None:
        """W tle, postęp pokazuje ``status``."""
        if self.remote(component):
            path = "/tts/install" if component == "supertonic" else "/install?model=parakeet"
            await self._call("POST", path, timeout=120)
            return
        self._known(component)
        self._errors.pop(component, None)
        self._jobs[component] = asyncio.create_task(self._run(component))

    async def wait(self) -> None:
        for job in list(self._jobs.values()):
            await job

    async def _run(self, component: str) -> None:
        try:
            await asyncio.to_thread(getattr(self, f"_install_{component}"))
            (self.root / f"{component}.installed").write_text("1", encoding="utf-8")
        except DomainError as exc:
            self._errors[component] = exc.message
        except Exception:
            log.exception("Instalacja składnika %s nieudana", component)
            self._errors[component] = "Instalacja nie powiodła się (szczegóły w logu serwera)."

    def _libraries(self, folder: str, packages: tuple[str, ...]) -> Path:
        """Osobny katalog na silnik: załadowanych bibliotek nie da się nadpisać w działającym procesie (Windows)."""
        site = self.root / folder
        name, version = packages[0].split("==")
        marker = f"{name.split('[')[0].replace('-', '_')}-{version}.dist-info"
        if not (site / marker).is_dir():
            self.offline.mkdir(parents=True, exist_ok=True)
            self._pip(site, packages, self.offline / "wheels")
        return site

    def _install_supertonic(self) -> None:
        site = self._libraries("site-sherpa", SHERPA_PACKAGES)
        target = self.root / "supertonic"
        if not (target / "voice.bin").is_file():
            self.offline.mkdir(parents=True, exist_ok=True)
            archive = self.offline / f"{SUPERTONIC_MODEL}.tar.bz2"
            if not archive.is_file():
                part = archive.with_suffix(".part")
                self._download(SUPERTONIC_URL, part, SUPERTONIC_SHA256)
                part.replace(archive)
            staging = self.root / "supertonic.part"
            shutil.rmtree(staging, ignore_errors=True)
            with tarfile.open(archive) as packed:
                packed.extractall(staging, filter="data")
            shutil.rmtree(target, ignore_errors=True)
            (staging / SUPERTONIC_MODEL).rename(target)
            shutil.rmtree(staging, ignore_errors=True)
            archive.unlink(missing_ok=True)
        self._load_supertonic(site, target)  # sprawdzenie, że się ładuje

    def _install_parakeet(self) -> None:
        site = self._libraries("site-asr", ASR_PACKAGES)
        target = self.root / "parakeet"
        if not target.is_dir():
            staging = self.root / "parakeet.part"
            shutil.rmtree(staging, ignore_errors=True)
            self._load_parakeet(site, staging)
            staging.rename(target)
        else:
            self._load_parakeet(site, target)

    def _install_piper(self) -> None:
        site = self._libraries("site-piper", PIPER_PACKAGES)
        self.voices_dir.mkdir(parents=True, exist_ok=True)
        missing = [v for v in PIPER_VOICES if not (self.voices_dir / f"{v}.onnx.json").is_file()]
        if not missing:
            return
        done = subprocess.run(  # noqa: S603 - stałe argumenty
            [sys.executable, "-m", "piper_tts.download_voices", *missing, "--download-dir", str(self.voices_dir)],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=1800,
            env={**os.environ, "PYTHONPATH": str(site)},
            cwd=self.voices_dir,
        )
        if done.returncode:
            log.error("Pobieranie głosów Pipera nieudane: %s", done.stderr[-4000:])
            raise _fail("voices", "Nie udało się pobrać głosów Pipera (szczegóły w logu serwera).")

    async def remove(self, component: str) -> None:
        """Kasuje model i głosy. Biblioteki zostają: załadowanych plików nie da się usunąć (Windows)."""
        if self.remote(component):  # z modeli serwera mowy korzysta też dyktowanie
            raise _fail("server", "Modeli na serwerze mowy nie usuwa się z Talkera.", 409)
        self._known(component)
        async with self._lock:
            (self.root / f"{component}.installed").unlink(missing_ok=True)
            if component == "supertonic":
                self._supertonic = None
            if component == "parakeet":
                self._recognizer = None
            if component == "piper":
                self.stop()
            folder = self.voices_dir if component == "piper" else self.root / component
            await asyncio.to_thread(shutil.rmtree, folder, True)

    # ------------------------------------------------------------ czy serwery odpowiadają

    async def down(self, voice: str, piper: dict[str, str], *, hearing: bool = True) -> str:
        """Dlaczego nie da się teraz rozmawiać tym głosem, bo zawiódł serwer w sieci. Pusty, gdy jest dobrze.
        Silników na serwerze XBPM nie odpytujemy: działają w jego procesie. Bez ``hearing`` (sam odsłuch) nie
        liczy się rozpoznawanie mowy."""
        needed = ["parakeet"] if hearing and self.remote("parakeet") else []
        address = ""
        if voice.startswith("piper:"):
            if piper.get("source") == "server":
                address = piper.get("url", "").rstrip("/")
        elif self.remote("supertonic"):
            needed.append("supertonic")
        if not needed and not address:
            return ""
        key = (self.server_url(), address, *needed)
        async with self._health_lock:  # wiele stron naraz to jedno zapytanie do serwera
            checked = self._health.get(key)
            if checked and time.monotonic() - checked[0] < self.health_seconds:
                return checked[1]
            reason = ""
            for component in needed:
                state = await self._remote_state(component)
                if not state["installed"]:
                    reason = state["error"] or "Serwer mowy nie ma zainstalowanego modelu."
                    break
            if not reason and address and await self._responds(address) is None:
                reason = "Serwer Pipera nie odpowiada."
            self._health[key] = (time.monotonic(), reason)
            return reason

    # ------------------------------------------------------------ serwer Pipera

    @property
    def local_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    async def _responds(self, url: str) -> list[str] | None:
        try:
            async with httpx.AsyncClient(timeout=3, trust_env=False) as client:
                response = await client.get(f"{url}/voices")
            response.raise_for_status()
            return sorted(response.json())
        except (httpx.HTTPError, ValueError):
            return None

    async def _start_server(self) -> None:
        async with self._server_lock:
            # działający serwer (także z drugiego węzła XBPM) zostaje w użyciu
            if await self._responds(self.local_url) is not None:
                return
            if not self.installed("piper"):
                raise _fail("missing", "Piper nie jest zainstalowany. Zrób to w Ustawieniach, zakładka Dodatki.", 409)
            self.stop()
            logfile = (self.root / "piper.log").open("wb")
            try:
                self._server = subprocess.Popen(  # noqa: S603 - stałe argumenty
                    [
                        sys.executable,
                        "-m",
                        "piper_tts.http_server",
                        "--host",
                        "127.0.0.1",
                        "--port",
                        str(self.port),
                        "-m",
                        PIPER_VOICES[0],
                        "--data-dir",
                        str(self.voices_dir),
                    ],
                    stdout=logfile,
                    stderr=logfile,
                    env={**os.environ, "PYTHONPATH": str(self.root / "site-piper")},
                    cwd=self.voices_dir,
                )
            finally:
                logfile.close()
            for _ in range(120):
                if self._server.poll() is not None:
                    break
                if await self._responds(self.local_url) is not None:
                    return
                await asyncio.sleep(0.5)
            self.stop()
            raise _fail("piper", "Serwer Pipera nie wystartował (szczegóły w piper.log w danych dodatku).", 502)

    def stop(self) -> None:
        if self._server is not None and self._server.poll() is None:
            self._server.terminate()
            try:
                self._server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._server.kill()
        self._server = None

    async def check_piper(self, piper: dict[str, str]) -> list[str]:
        """Głosy, które pokazuje serwer Pipera (własny albo uruchamiany przez dodatek)."""
        if piper.get("source") == "server":
            url = piper.get("url", "").rstrip("/")
        else:
            await self._start_server()
            url = self.local_url
        voices = await self._responds(url)
        if voices is None:
            raise _fail("piper", "Serwer Pipera nie odpowiada pod tym adresem.", 502)
        return voices

    async def _piper(self, text: str, voice: str, speed: float, piper: dict[str, str]) -> bytes:
        if piper.get("source") == "server":
            url = piper.get("url", "").rstrip("/")
            if not url:
                raise _fail("piper", "Podaj adres serwera Pipera w Ustawieniach, zakładka Dodatki.", 409)
        else:
            await self._start_server()
            url = self.local_url
        body = {"text": text, "voice": voice, "length_scale": round(1 / speed, 3)}
        try:
            async with httpx.AsyncClient(timeout=60, trust_env=False) as client:
                for path in ("/synthesize", "/"):  # starsze wersje piper-tts mają tylko „/”
                    async with client.stream("POST", url + path, json=body) as response:
                        if response.status_code in (404, 405) and path != "/":
                            continue
                        response.raise_for_status()
                        audio = bytearray()
                        async for chunk in response.aiter_bytes():
                            audio += chunk
                            if len(audio) > MAX_AUDIO:
                                raise _fail("piper", "Serwer Pipera zwrócił za duże nagranie.", 502)
                        break
        except httpx.HTTPError:
            self._health.clear()
            log.warning("Serwer Pipera nie odpowiada", exc_info=True)
            raise _fail("piper", "Serwer Pipera nie odpowiada pod tym adresem.", 502) from None
        if not audio.startswith(b"RIFF"):
            raise _fail("piper", "Serwer Pipera nie zwrócił nagrania WAV.", 502)
        return bytes(audio)

    # ------------------------------------------------------------ synteza

    def ready(self, voice: str, piper: dict[str, str]) -> bool:
        if voice.startswith("piper:"):
            return self.installed("piper") or (piper.get("source") == "server" and bool(piper.get("url")))
        return self.available("supertonic")

    def _speak(self, text: str, voice: int, speed: float, language: str) -> bytes:
        if self._supertonic is None:
            self._supertonic = self._load_supertonic(self.root / "site-sherpa", self.root / "supertonic")
        return self._supertonic(text, voice, speed, language)

    async def say(
        self, text: str, voice: str, *, speed: float, hour_style: str, piper: dict[str, str], language: str = "pl"
    ) -> tuple[str, bytes]:
        """Jedyna droga do syntezy. Zwraca to, co zostało przeczytane (liczby słowami), i nagranie WAV."""
        if voice not in VOICES:
            raise _fail("voice", "Nie ma takiego głosu.")
        if voice.startswith("piper:") and language != "pl":
            raise _fail("voice", "Głosy Pipera są tylko polskie. Wybierz głos Supertonic.")
        read = spoken(text, hour_style, language)
        if not read:
            raise _fail("empty", "Nie ma czego przeczytać.")
        kind, name = voice.split(":", 1)
        if kind == "piper":
            return read, await self._piper(read, name, speed, piper)
        if self.remote("supertonic"):
            body = {"text": read, "voice": int(name), "speed": speed, "language": language}
            audio = (await self._call("POST", "/tts/speak", json=body, timeout=60)).content
            if not audio.startswith(b"RIFF"):
                raise _fail("server", "Serwer mowy nie zwrócił nagrania WAV.", 502)
            return read, audio
        if not self.installed("supertonic"):
            raise _fail("missing", "Supertonic nie jest zainstalowany. Zrób to w Ustawieniach, zakładka Dodatki.", 409)
        async with self._lock:  # jeden model w pamięci, nagrania po kolei
            return read, await asyncio.to_thread(self._speak, read, int(name), speed, language)

    # ------------------------------------------------------------ słuchanie

    def _hear(self, frames: bytes, language: str) -> str:
        if self._recognizer is None:
            self._recognizer = self._load_parakeet(self.root / "site-asr", self.root / "parakeet")
        return self._recognizer(frames, language)

    async def hear(self, audio: bytes, language: str) -> str:
        """Tekst z nagrania. Nagranie żyje tylko w pamięci, nie trafia na dysk."""
        if not self.available("parakeet"):
            raise _fail("missing", "Rozpoznawanie mowy nie jest zainstalowane.", 409)
        frames = wav_frames(audio)
        if self.remote("parakeet"):
            response = await self._call(
                "POST",
                "/transcribe",
                params={"language": language},
                content=audio,
                headers={"Content-Type": "audio/wav"},
                timeout=90,
            )
            try:
                return str(response.json()["text"]).strip()
            except (ValueError, KeyError, TypeError):
                raise _fail("server", "Serwer mowy zwrócił błąd.", 502) from None
        async with self._ear:
            text = await asyncio.to_thread(self._hear, frames, language)
        return text.strip()
