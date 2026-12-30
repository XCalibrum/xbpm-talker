# SPDX-License-Identifier: Apache-2.0
"""Talker: dodatek do XBPM (rozmowy głosowe z agentem). Trasy są pod ``/api/x/talker``."""

from __future__ import annotations

from typing import Any


def create(host: Any) -> Any:
    from talker_addon.api import create_router

    return create_router(host)
