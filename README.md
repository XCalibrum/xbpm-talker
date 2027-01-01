# XBPM Talker

Add-on for XBPM: voice conversations with an agent. Work in progress.

[Polski](README.pl.md)

## What works

- List of conversations (tiles and table, search, pages) and sharing.
- Conversation editor: language (Polish or English), goal, what the agent should find out, what must not be said,
  greeting, voice with preview, style, look of the page, processes during the conversation, limits. Lists (options,
  bans, result fields) are added in a window.
- Conversation page from a link: consent, read only form, live captions, turn taking with the option to interrupt
  the agent, end at any time. The link and access are set in the trigger service. The link works for anyone who has it or only for signed in users, optionally also
  through the XBPM bridge.
- Listening in XBPM guides: a “Present” step can offer to read its bubble aloud with the voice from the Talker settings.
  The icon is hidden when the speech server does not respond. Needs XBPM with the `guides` module 0.5.0.
- A conversation director fills the fields and asks follow up questions. It has no tools and no company data, and
  the server checks every value.
- Server side limits: conversation length, conversations at once, starts per address, minutes per day.
- Everything the agent reads aloud is written out in words (Polish with inflection, or English): numbers, dates,
  hours, amounts and identifiers. Fields and captions keep digits.
- The author's texts (title, description, greeting, goal, forbidden things, style, field names and hints, options,
  fallback message) have language versions as in XBPM forms: a translation icon next to the field, after the
  conversation is added. The guest gets the version in their language, otherwise the author's text. Collected data and
  process values do not depend on the language. Needs XBPM with the `addons` module 0.12.0.

## An agent builds the conversation

An XBPM agent in guide mode (or with a skill that grants processes or trigger services) can create and change a
conversation from a description and add the “Conversation” trigger. The guest link, access and processes during the
conversation are set by a person, and the agent does not change a conversation whose link is on.

## After the conversation

- In XBPM add a trigger service of the “Conversation” kind, pick the conversation and an event name. A process waiting
  for that event gets the collected fields (also as parameters with the same keys), a summary, the transcript, the end
  reason and the duration. This is data from the guest, so XBPM treats it as external. Interrupted conversations start a
  process only when you turn that on.
- The conversation log (in the conversation editor) is visible to the owner and administrators: transcript, fields,
  processes, deletion. Conversations are deleted after the configured retention time.

## Privacy

Recordings are not stored. The guest's voice stays on the XBPM server (or goes to your speech server) and the transcript is read by the director
model (it may run at an external provider, which the page says before the start). The transcript stays in the add-on
database for the configured number of days. The browser microphone needs https or localhost.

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

## New in this version

A live editor for the look of the conversation page (drag elements in the preview, ready styles, own colour, icon or
picture of the agent) and a “Conversation with an agent” block in the XBPM page editor. Earlier: access without sign-in, signed-in users only or guests with a one-time code; the guest's browser language;
processes the agent may consult during the talk (only allowed result fields reach the model); confirmation of the
findings by the server; a guard against attempts to break the rules. Your own model server:
[docs/model-server.md](docs/model-server.md).
