# SPDX-License-Identifier: Apache-2.0
"""Kształt rozmowy i ustawień dodatku, sprawdzany na serwerze."""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from talker_addon.speech import DEFAULT_VOICE, VOICES

Mode = Literal["local", "openai"]
FieldType = Literal["text", "number", "date", "time", "boolean", "choice", "amount", "phone", "email"]
#: elementy strony rozmowy, te same co w ``web-src/public/look.js``
BLOCKS = ("title", "intro", "talk", "captions", "fields")
Block = Literal["title", "intro", "talk", "captions", "fields"]
ICONS = (
    "mic", "phone", "headphones", "message", "wave", "sparkles", "bot", "smile", "heart", "calendar", "cart", "help"
)  # fmt: skip
#: własny obrazek agenta: mały, tylko rastrowy (SVG mógłby nieść skrypt)
IMAGE = r"^(data:image/(png|jpeg|webp);base64,[A-Za-z0-9+/]+={0,2})?$"


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Limits(_Body):
    """``None`` w rozmowie: obowiązuje wartość z ustawień dodatku."""

    max_minutes: int | None = Field(None, ge=1, le=60)
    max_parallel: int | None = Field(None, ge=1, le=20)
    starts_per_hour: int | None = Field(None, ge=1, le=100)
    minutes_per_day: int | None = Field(None, ge=1, le=1440)
    keep_days: int | None = Field(None, ge=1, le=3650)


DEFAULT_LIMITS = {"max_minutes": 10, "max_parallel": 3, "starts_per_hour": 10, "minutes_per_day": 120, "keep_days": 30}


class Wanted(_Body):
    """Czego agent ma się dowiedzieć."""

    key: str = Field("", max_length=60)
    name: str = Field(min_length=1, max_length=80)
    type: FieldType = "text"
    required: bool = False
    hint: str = Field("", max_length=300)
    options: list[str] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def _choices(self) -> Wanted:
        self.options = [o.strip()[:80] for o in self.options if o.strip()] if self.type == "choice" else []
        if self.type == "choice" and len(self.options) < 2:
            raise ValueError(f"Pole „{self.name}” potrzebuje co najmniej dwóch opcji.")
        return self


def slug(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name.replace("ł", "l").replace("Ł", "L"))
    plain = plain.encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", plain).strip("_")[:50] or "pole"


class Section(_Body):
    """Sekcja „Ustaleń” na stronie rozmowy."""

    title: str = Field("", max_length=80)
    columns: int = Field(2, ge=1, le=4)
    #: klucze pól w kolejności wyświetlania, ``#2`` to pole bez klucza o tym numerze na liście
    fields: list[str] = Field(default_factory=list, max_length=30)


Hideable = Literal["title", "intro", "captions", "fields"]


class ScreenLayout(_Body):
    """Własny układ ekranu „w trakcie” albo „po rozmowie”. Bez niego ekran wygląda jak przed rozmową."""

    order: list[Block] = Field(default_factory=lambda: list(BLOCKS), max_length=10)
    hidden: list[Hideable] = Field(default_factory=list, max_length=4)
    sections: list[Section] = Field(default_factory=list, max_length=20)
    #: puste: opis sprzed rozmowy
    intro: str = Field("", max_length=4000)


class Page(_Body):
    """Wygląd strony rozmowy. Kolory daje motyw XBPM."""

    title: str = Field("", max_length=120)
    intro: str = Field("", max_length=4000)
    icon: str = Field("mic", pattern=rf"^({'|'.join(ICONS)})$")
    image: str = Field("", max_length=200_000, pattern=IMAGE)
    button: Literal["circle", "pill"] = "circle"
    start_label: str = Field("", max_length=60)
    #: układ „Ustaleń”, puste: wszystkie pola po kolei. Pola spoza sekcji idą na koniec.
    sections: list[Section] = Field(default_factory=list, max_length=20)
    #: teksty przy przycisku startu; puste: domyślne w języku gościa (informacji o AI nie da się usunąć)
    notice: str = Field("", max_length=300)
    data_note: str = Field("", max_length=800)
    consent: str = Field("", max_length=200)
    hint: str = Field("", max_length=300)
    order: list[Block] = Field(default_factory=lambda: list(BLOCKS), max_length=10)
    #: zgody i przycisków rozmowy (``talk``) nie da się ukryć
    hidden: list[Hideable] = Field(default_factory=list, max_length=4)
    screens: dict[Literal["talk", "end"], ScreenLayout] = Field(default_factory=dict)
    #: napisy w trakcie i po rozmowie, puste: domyślne w języku gościa
    end_button: str = Field("", max_length=60)
    farewell: str = Field("", max_length=300)
    again_button: str = Field("", max_length=60)
    #: widok, gdy rozmawiać się nie da (np. serwer mowy nie odpowiada), puste: domyślne w języku gościa
    off_title: str = Field("", max_length=120)
    off_text: str = Field("", max_length=600)

    @field_validator("order")
    @classmethod
    def _order(cls, value: list[Block]) -> list[Block]:
        return list(dict.fromkeys([*value, *BLOCKS]))

    def look(self) -> dict[str, Any]:
        """To, co dostaje strona gościa (tytuł i opis idą osobno)."""
        return self.model_dump(exclude={"title", "intro"})


class ProcessRef(_Body):
    """Proces w trakcie rozmowy. Bez opisu ``use`` i bez pól w ``say`` agent go w ogóle nie widzi."""

    id: str = Field(min_length=1, max_length=64)
    name: str = Field("", max_length=200)
    #: do czego agent go używa, czyta to model
    use: str = Field("", max_length=300)
    #: pola wyniku, które wolno powiedzieć gościowi, reszta nie idzie dalej
    say: list[str] = Field(default_factory=list, max_length=30)
    #: parametry wypełniane przez serwer danymi zalogowanego gościa, model ich nie widzi i nie może zmienić
    guest_params: dict[str, Literal["email", "name", "record_id"]] = Field(default_factory=dict, max_length=20)
    #: ile sekund czekamy na wynik, potem agent mówi komunikat zastępczy
    timeout: int = Field(45, ge=5, le=180)
    fallback: str = Field("", max_length=600)

    @field_validator("say")
    @classmethod
    def _say(cls, value: list[str]) -> list[str]:
        return list(dict.fromkeys(v.strip()[:80] for v in value if v.strip()))


class Access(_Body):
    """Kto wejdzie z linku. Ustawia się to w wyzwalaczu rozmowy."""

    access: Literal["link", "login", "guest"] = "link"
    external: bool = False

    @model_validator(mode="after")
    def _inside(self) -> Access:
        if self.access == "login":
            self.external = False
        return self


class ConversationIn(_Body):
    name: str = Field(min_length=1, max_length=100)
    goal: str = Field("", max_length=4000)
    fields: list[Wanted] = Field(default_factory=list, max_length=30)
    forbidden: str = Field("", max_length=4000)
    greeting: str = Field("", max_length=600)
    language: Literal["pl", "en"] = "pl"
    #: kto wejdzie z linku: bez logowania, tylko zalogowani w XBPM albo gość z kodem
    access: Literal["link", "login", "guest"] = "link"
    #: link działa też przez most (z zewnątrz firmy), nie przy ``access = login``
    external: bool = False
    #: pusty tryb i głos: z ustawień dodatku
    mode: Literal["", "local", "openai"] = ""
    voice: str = ""
    openai_voice: str = Field("", max_length=40)
    speed: float = Field(1.0, ge=0.7, le=1.4)
    style: str = Field("", max_length=2000)
    page: Page = Field(default_factory=Page)
    processes: list[ProcessRef] = Field(default_factory=list, max_length=20)
    limits: Limits = Field(default_factory=Limits)

    @field_validator("voice")
    @classmethod
    def _voice(cls, value: str) -> str:
        if value and value not in VOICES:
            raise ValueError("Nie ma takiego głosu.")
        return value

    @model_validator(mode="after")
    def _language(self) -> ConversationIn:
        if self.language != "pl" and self.voice.startswith("piper:"):
            raise ValueError("Głosy Pipera są tylko polskie. Do rozmowy po angielsku wybierz głos Supertonic.")
        if self.access == "login":
            self.external = False
        return self

    @model_validator(mode="after")
    def _keys(self) -> ConversationIn:
        """Klucz pola nie zmienia się po zmianie nazwy: po nim proces dostanie wartość."""
        used: set[str] = set()
        for item in self.fields:
            base = slug(item.key or item.name)
            key, n = base, 2
            while key in used:
                key, n = f"{base}_{n}", n + 1
            used.add(key)
            item.key = key
        keys = {f"#{i}": item.key for i, item in enumerate(self.fields)} | {item.key: item.key for item in self.fields}
        screens = self.page.screens.values()
        for section in [*self.page.sections, *(s for screen in screens for s in screen.sections)]:
            section.fields = list(dict.fromkeys(k for ref in section.fields if (k := keys.get(ref))))
        return self


class OpenAi(_Body):
    credential_id: str = Field("", max_length=64)
    model: str = Field("", max_length=80)
    voice: str = Field("", max_length=40)


class Piper(_Body):
    source: Literal["install", "server"] = "install"
    url: str = Field("", max_length=300)

    @model_validator(mode="after")
    def _address(self) -> Piper:
        if self.url:
            parts = urlsplit(self.url)
            if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.query:
                raise ValueError("Adres serwera Pipera to np. http://serwer:5000.")
        return self


class SpeechServer(_Body):
    """Serwer mowy w sieci dla Supertonic i Parakeet. Pusty adres: działają na serwerze XBPM."""

    url: str = Field("", max_length=300)
    credential_id: str = Field("", max_length=64)

    @model_validator(mode="after")
    def _address(self) -> SpeechServer:
        self.url = self.url.strip().rstrip("/")
        if self.url:
            parts = urlsplit(self.url)
            if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
                raise ValueError("Adres serwera mowy to np. http://serwer:8765, bez loginu i hasła.")
            if parts.query or parts.fragment:
                raise ValueError("Adres serwera mowy nie może mieć parametrów.")
        return self


class Director(_Body):
    """Wykonawca i model reżysera rozmowy. Puste: model z AI poola systemowego."""

    runtime: Literal["", "claude-cli", "copilot-cli", "cursor-cli", "openai-compatible"] = ""
    model: str = Field("", max_length=120)
    #: model myślący (np. w Ollamie) ma odpowiadać od razu, tylko API zgodne z OpenAI
    no_thinking: bool = False


class Settings(_Body):
    mode: Mode = "local"
    voice: str = DEFAULT_VOICE
    hour_style: Literal["oficjalnie", "potocznie"] = "oficjalnie"
    openai: OpenAi = Field(default_factory=OpenAi)
    piper: Piper = Field(default_factory=Piper)
    speech: SpeechServer = Field(default_factory=SpeechServer)
    director: Director = Field(default_factory=Director)
    limits: Limits = Field(default_factory=lambda: Limits(**DEFAULT_LIMITS))

    @field_validator("voice")
    @classmethod
    def _voice(cls, value: str) -> str:
        if value not in VOICES:
            raise ValueError("Nie ma takiego głosu.")
        return value

    @model_validator(mode="after")
    def _limits(self) -> Settings:
        for key, value in DEFAULT_LIMITS.items():
            if getattr(self.limits, key) is None:
                setattr(self.limits, key, value)
        return self
