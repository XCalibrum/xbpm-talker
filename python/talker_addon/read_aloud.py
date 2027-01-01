# SPDX-License-Identifier: Apache-2.0
"""Odsłuch tekstów XBPM (``router.read_aloud``), np. kroków „Prezentuj” przewodników. Czyta głos z ustawień
dodatku. Nie słucha, więc rozpoznawanie mowy nie jest tu potrzebne."""

from __future__ import annotations

import io
import wave
from collections import OrderedDict
from collections.abc import Callable

from talker_addon.model import Settings
from talker_addon.sentences import sentences
from talker_addon.speech import DEFAULT_VOICE, Speech, _fail

LANGUAGES = ("pl", "en")
#: dłuższe teksty obcinamy (krok przewodnika ma do 4000 znaków treści i tytuł)
MAX_TEXT = 4500
#: tyle ostatnich nagrań pamiętamy: ten sam dymek klika wiele osób
CACHED = 16
#: przerwa po zdaniu
PAUSE_SECONDS = 0.25


def join_wav(parts: list[bytes]) -> bytes:
    """Nagrania kolejnych zdań w jedno (ten sam silnik, więc ten sam format)."""
    if len(parts) == 1:
        return parts[0]
    out = io.BytesIO()
    with wave.open(out, "wb") as whole:
        for n, part in enumerate(parts):
            with wave.open(io.BytesIO(part)) as one:
                if not n:
                    whole.setparams(one.getparams())
                elif one.getparams()[:3] != whole.getparams()[:3]:
                    raise _fail("synthesis", "Nie udało się połączyć nagrania.", 502)
                frames = one.readframes(one.getnframes())
                silence = bytes(int(one.getframerate() * PAUSE_SECONDS) * one.getsampwidth() * one.getnchannels())
            whole.writeframes(frames + (silence if n < len(parts) - 1 else b""))
    return out.getvalue()


class ReadAloud:
    def __init__(self, speech: Speech, settings: Callable[[], Settings]) -> None:
        self.speech = speech
        self.settings = settings
        self._kept: OrderedDict[tuple[str, float, str, str, str], bytes] = OrderedDict()

    def _voice(self, language: str) -> str:
        """Głos z ustawień, a dla angielskiego zamiast polskiego głosu Pipera domyślny Supertonic."""
        voice = self.settings().voice
        return DEFAULT_VOICE if language != "pl" and voice.startswith("piper:") else voice

    async def available(self, language: str) -> bool:
        """Czy teraz da się przeczytać: język, zainstalowany głos i odpowiadający serwer mowy."""
        if language not in LANGUAGES:
            return False
        voice, piper = self._voice(language), self.settings().piper.model_dump()
        return self.speech.ready(voice, piper) and not await self.speech.down(voice, piper, hearing=False)

    async def say(self, text: str, language: str) -> bytes:
        """Nagranie WAV całego tekstu, zdanie po zdaniu."""
        if language not in LANGUAGES:
            raise _fail("voice", "Odsłuch jest po polsku i angielsku.")
        current = self.settings()
        voice = self._voice(language)
        key = (voice, 1.0, current.hour_style, language, text[:MAX_TEXT])
        if key in self._kept:
            self._kept.move_to_end(key)
            return self._kept[key]
        parts = []
        for sentence in sentences(text[:MAX_TEXT]):
            _, audio = await self.speech.say(
                sentence,
                voice,
                speed=1.0,
                hour_style=current.hour_style,
                piper=current.piper.model_dump(),
                language=language,
            )
            parts.append(audio)
        if not parts:
            raise _fail("empty", "Nie ma czego przeczytać.")
        whole = join_wav(parts)
        self._kept[key] = whole
        while len(self._kept) > CACHED:
            self._kept.popitem(last=False)
        return whole
