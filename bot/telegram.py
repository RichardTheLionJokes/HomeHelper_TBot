"""Создание Bot с единой настройкой прокси до Telegram Bot API.

`api.telegram.org` в некоторых сетях блокируется отдельно от самого Telegram
(мессенджер ходит по MTProto, Bot API — обычный HTTPS). Тогда нужен VPN или
локальный прокси; адрес задаётся в `TELEGRAM_PROXY`.
"""

from __future__ import annotations

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode


def make_bot(token: str, proxy: str = "", *, html: bool = True) -> Bot:
    """Bot с прокси из настроек. Пустой proxy — прямое подключение.

    Для socks5 нужен пакет aiohttp-socks (он в requirements).
    """
    session = AiohttpSession(proxy=proxy.strip()) if proxy.strip() else None
    default = DefaultBotProperties(parse_mode=ParseMode.HTML) if html else None
    return Bot(token, session=session, default=default)
