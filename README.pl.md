# XBPM Talker

Dodatek do XBPM: rozmowy głosowe z agentem. W budowie.

[English](README.md)

## Co już działa

- Lista rozmów (kafelki i tabela, szukanie, strony) i udostępnianie.
- Edytor rozmowy: cel, czego agent ma się dowiedzieć, czego nie wolno mówić, powitanie, głos z odsłuchem, styl,
  wygląd strony, procesy w trakcie, limity.
- Ustawienia dodatku: tryb głosu (lokalny albo OpenAI), pobieranie modeli, domyślny głos, Piper, reżyser, limity.
- Wszystko, co agent czyta na głos, jest zapisywane słownie z polską odmianą: liczby, daty, godziny, kwoty i numery.
  Pola i napisy zostają z cyframi.

Jeszcze nie ma strony rozmowy, reżysera ani uruchamiania procesu po rozmowie. Tryb OpenAI ma na razie tylko
ustawienia i nie był sprawdzony z prawdziwym kluczem.

## Głosy w trybie lokalnym

| Składnik | Do czego | Licencja |
|---|---|---|
| Supertonic 3 | głos (10 głosów) | OpenRAIL-M (ograniczenia użycia) |
| NVIDIA Parakeet TDT 0.6B v3 | rozpoznawanie mowy | CC BY 4.0 |
| Piper | głosy zapasowe (3 polskie) | GPL-3.0, osobny program |

Instaluje je administrator serwera w Ustawieniach, zakładka Dodatki. Piper ma dwa warianty: instalacja przez Talkera
(serwer HTTP na `127.0.0.1:5710`) albo adres własnego serwera. Dodatek nie importuje Pipera i nie ma go w paczce.

Bez Internetu (katalog danych dodatku to `addons-data/talker`):

- paczki `*.whl` do `offline/wheels`,
- archiwum `sherpa-onnx-supertonic-3-tts-int8-2026-05-11.tar.bz2` do `offline`,
- pliki modelu Parakeet do `parakeet`,
- głosy Pipera (`.onnx` i `.onnx.json`) do `piper-voices`.

## Budowanie

```
npm install
npm run pack
```

Paczka: `dist/xbpm-talker.zip`. Instalacja w XBPM: Ustawienia, zakładka Dodatki, wgraj plik.

Testy (z katalogu `backend` XBPM):

```
.venv/Scripts/python -m pytest ../../xbpm-talker/tests -c pyproject.toml --rootdir=. -p tests.fixtures
```

Licencja: Apache 2.0.
