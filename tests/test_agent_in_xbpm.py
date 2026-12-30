# SPDX-License-Identifier: Apache-2.0
"""Narzędzia dla agentów: rozmowa z opisu, granice (link, obce dane, prawa). Uruchomienie jak w ``test_in_xbpm.py``."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

pytest.importorskip("modules.addons", reason="test działa tylko w środowisku XBPM")

from app.core.errors import DomainError  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_talk_in_xbpm import setup  # noqa: E402


async def test_agent_builds_a_conversation_but_does_not_publish(client: Any, settings: Any, tmp_path: Path) -> None:
    fake, published, _ = await setup(client, settings, tmp_path)
    router = fake.router
    tools = {t["name"]: t for t in router.agent_tools["tools"]}
    host = router.talk.host
    actor = SimpleNamespace(user_id="u1", require=lambda _p: None)
    host.can_edit = lambda _actor, _owner: True

    async with host.session() as s:

        def call(foreign: bool = False) -> Any:
            return SimpleNamespace(session=s, actor=actor, foreign=foreign)

        with pytest.raises(DomainError, match="spoza firmy"):
            await tools["create_conversation"]["run"](call(True), {"name": "Ankieta", "goal": "Zbierz opinie."})
        with pytest.raises(DomainError, match="Zły opis"):
            await tools["create_conversation"]["run"](
                call(), {"name": "Ankieta", "fields": [{"name": "A", "type": "x"}]}
            )
        made = await tools["create_conversation"]["run"](
            call(), {"name": "Ankieta", "goal": "Zbierz opinie.", "fields": [{"name": "Ocena", "type": "number"}]}
        )
        ident = made["id"]
        await tools["update_conversation"]["run"](
            call(), {"id": ident, "fields": [{"name": "Ocena", "required": True}, {"name": "Uwagi"}]}
        )
        got = await tools["get_conversation"]["run"](call(), {"id": ident})
        assert [f["key"] for f in got["fields"]] == ["ocena", "uwagi"] and got["goal"] == "Zbierz opinie."
        assert got["has_link"] is False

        # rozmowę z linkiem zmienia tylko człowiek
        for name, args in (("update_conversation", {"goal": "Inny."}), ("delete_conversation", {})):
            with pytest.raises(DomainError, match="wyłącza link"):
                await tools[name]["run"](call(), {"id": published, **args})

        assert (await tools["delete_conversation"]["run"](call(), {"id": ident}))["deleted"]
        await s.commit()
    assert router.store.conversation(ident) is None and router.store.conversation(published) is not None
