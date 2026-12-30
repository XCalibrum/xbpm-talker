# XBPM Talker

Add-on for XBPM: voice conversations with an agent. Work in progress.

[Polski](README.pl.md)

## What works

- List of conversations (tiles and table, search, pages) and sharing.
- Conversation editor: goal, what the agent should find out, what must not be said, greeting, voice with preview,
  style, look of the page, processes used during the conversation, limits.
- Add-on settings: voice mode (local or OpenAI), model downloads, default voice, Piper, director, limits.
- Everything the agent reads aloud is written out in Polish words with inflection: numbers, dates, hours, amounts and
  identifiers. Fields and captions keep digits. The conversation language is Polish.

Not there yet: the conversation page, the director and starting a process afterwards. The OpenAI mode only has
settings so far and was not tried with a real key.

## Voices in the local mode

| Component | Purpose | License |
|---|---|---|
| Supertonic 3 | speech (10 voices) | OpenRAIL-M (use restrictions) |
| NVIDIA Parakeet TDT 0.6B v3 | speech recognition | CC BY 4.0 |
| Piper | spare voices (3 Polish) | GPL-3.0, separate program |

The server administrator installs them in Settings, Add-ons tab. Piper comes in two ways: installed by Talker (HTTP
server on `127.0.0.1:5710`) or the address of your own server. The add-on does not import Piper and does not ship it.

Without Internet (the data folder of the add-on is `addons-data/talker`):

- `*.whl` packages into `offline/wheels`,
- the archive `sherpa-onnx-supertonic-3-tts-int8-2026-05-11.tar.bz2` into `offline`,
- Parakeet model files into `parakeet`,
- Piper voices (`.onnx` and `.onnx.json`) into `piper-voices`.

## Building

```
npm install
npm run pack
```

Package: `dist/xbpm-talker.zip`. Install in XBPM: Settings, Add-ons tab, upload the file.

Tests (from the XBPM `backend` folder):

```
.venv/Scripts/python -m pytest ../../xbpm-talker/tests -c pyproject.toml --rootdir=. -p tests.fixtures
```

License: Apache 2.0.
