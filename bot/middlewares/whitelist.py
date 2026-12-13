"""Белый список Telegram user_id: бот отвечает только своим.

Посторонние молча игнорируются: ни ответа, ни записи в БД. Отвечать
«доступ запрещён» не нужно — это подтверждает, что бот жив.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

log = logging.getLogger(__name__)

# Типы обновлений, у которых есть автор (from_user).
_USER_ATTRS = (
    "message",
    "edited_message",
    "channel_post",
    "edited_channel_post",
    "callback_query",
    "inline_query",
    "chosen_inline_result",
    "shipping_query",
    "pre_checkout_query",
    "my_chat_member",
    "chat_member",
    "chat_join_request",
)


def _user_id_from_event(event: TelegramObject) -> int | None:
    """Достаёт user_id из обновления, если aiogram не положил event_from_user."""
    for attr in _USER_ATTRS:
        nested = getattr(event, attr, None)
        user = getattr(nested, "from_user", None)
        if user is not None:
            return int(user.id)
    return None


class WhitelistMiddleware(BaseMiddleware):
    """Пропускает обновления только от разрешённых пользователей."""

    def __init__(self, allowed: set[int]) -> None:
        self.allowed = frozenset(allowed)

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        user_id = int(user.id) if user is not None else _user_id_from_event(event)
        if user_id is not None and user_id in self.allowed:
            return await handler(event, data)
        username = getattr(user, "username", None)
        who = f"@{username}" if username else "без username"
        log.warning(
            "Доступ отклонён: user_id=%s (%s). Добавьте этот id в ALLOWED_USER_IDS.",
            user_id if user_id is not None else "?",
            who,
        )
        return None
