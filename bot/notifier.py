"""Notifier: читает homehelper.notify и отправляет сообщения в Telegram.

Соглашение с 1С — обычный JSON::

    {
      "source": "telegram",            // транспорт; по умолчанию telegram
      "recipient": "123456789",        // универсальный получатель
      "message_id": "f0c1…",           // необязательно
      "status": "error",               // error | ok | info
      "text": "Не удалось провести чек: …"
    }

``user_id`` / ``chat_id`` остаются совместимыми алиасами ``recipient``.
Уведомления с неизвестным ``source`` не отправляются: notifier подтверждает
их и пишет предупреждение в лог — маршрутизацию для новых транспортов нужно
добавлять явно.

Получатель проверяется по ``ALLOWED_USER_IDS``: если список задан, уведомление
на чужой ``recipient`` не отправляется, а подтверждается и логируется.

Если ``text`` нет, notifier соберёт короткое сообщение по ``status``.

Поллинг Telegram здесь **не запускается**: два процесса с одним токеном будут
отбирать друг у друга апдейты. Отправка сообщений и getUpdates независимы.

Запуск: python -m bot.notifier
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

import aio_pika
from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aio_pika.abc import AbstractIncomingMessage

from .config import Settings
from .queue.topology import NOTIFY_QUEUE
from .telegram import make_bot

log = logging.getLogger("homehelper.notifier")

MAX_TEXT = 4000
SEND_ATTEMPTS = 3

# Пока notifier умеет доставлять только в Telegram. Пустой source — старый
# контракт, тоже считаем Telegram.
TELEGRAM_SOURCES = {"telegram"}


def notification_source(payload: dict[str, Any]) -> str:
    """Транспорт уведомления: ``source`` из контракта, по умолчанию telegram."""
    return str(payload.get("source") or "telegram").strip().lower()


def message_ref(payload: dict[str, Any]) -> str:
    """Идентификатор сообщения для текста: message_id, затем старый receipt_uuid."""
    return str(payload.get("message_id") or payload.get("receipt_uuid") or "").strip()


def build_message(payload: dict[str, Any]) -> tuple[int, str] | None:
    """Достаёт из уведомления chat_id и текст. None — сообщение не по адресу."""
    if notification_source(payload) not in TELEGRAM_SOURCES:
        return None

    raw_recipient = (
        payload.get("recipient")
        or payload.get("user_id")
        or payload.get("chat_id")
        or payload.get("telegram_user_id")
    )
    try:
        user_id = int(raw_recipient)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if user_id <= 0:
        return None

    text = str(payload.get("text") or "").strip()
    if not text:
        status = str(payload.get("status") or "info").lower()
        if status in {"error", "failed", "failure"}:
            text = "⚠️ Не удалось провести чек."
        else:
            text = "✅ Чек обработан."
        ref = message_ref(payload)
        if ref:
            text += f"\n№ {ref}"

    return user_id, text[:MAX_TEXT]


def _log_title(payload: dict[str, Any]) -> str:
    return message_ref(payload) or str(payload.get("status") or "без номера")


async def handle_message(
    message: AbstractIncomingMessage,
    bot: Bot,
    allowed: set[int] | None = None,
) -> None:
    try:
        payload = json.loads(message.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        log.error("Битое уведомление удалено: %r", message.body[:200])
        await message.ack()
        return

    if not isinstance(payload, dict):
        log.error("Уведомление не объект, удалено: %r", payload)
        await message.ack()
        return

    source = notification_source(payload)
    if source not in TELEGRAM_SOURCES:
        log.warning(
            "Уведомление для источника '%s' не поддерживается, удалено: %s",
            source,
            payload,
        )
        await message.ack()
        return

    target = build_message(payload)
    if target is None:
        log.error("Уведомление без корректного recipient, удалено: %s", payload)
        await message.ack()
        return

    user_id, text = target
    if allowed and user_id not in allowed:
        log.warning(
            "Уведомление %s для %s не в белом списке ALLOWED_USER_IDS, удалено",
            _log_title(payload),
            user_id,
        )
        await message.ack()
        return

    for attempt in range(1, SEND_ATTEMPTS + 1):
        try:
            await bot.send_message(user_id, text, disable_web_page_preview=True)
            await message.ack()
            log.info("Уведомление %s отправлено пользователю %s", _log_title(payload), user_id)
            return
        except TelegramForbiddenError:
            log.warning("Пользователь %s заблокировал бота — уведомление удалено", user_id)
            await message.ack()
            return
        except TelegramBadRequest as exc:
            log.warning("Telegram отклонил уведомление для %s: %s", user_id, exc)
            await message.ack()
            return
        except Exception as exc:  # noqa: BLE001 - сеть/Telegram недоступны
            log.warning(
                "Отправка уведомления не удалась (%s/%s): %s",
                attempt,
                SEND_ATTEMPTS,
                exc,
            )
            if attempt < SEND_ATTEMPTS:
                await asyncio.sleep(2 * attempt)

    # Статус чека всё равно хранится в регистре 1С, поэтому не зацикливаем очередь.
    log.error("Уведомление %s не отправлено, удалено из очереди", _log_title(payload))
    await message.ack()


async def consume_forever(settings: Settings, bot: Bot) -> None:
    allowed = settings.allowed_user_id_set
    while True:
        try:
            connection = await aio_pika.connect_robust(settings.rabbitmq_url)
            async with connection:
                channel = await connection.channel()
                await channel.set_qos(prefetch_count=10)
                queue = await channel.declare_queue(NOTIFY_QUEUE, durable=True)
                log.info("Notifier слушает очередь %s", NOTIFY_QUEUE)
                async with queue.iterator() as iterator:
                    async for message in iterator:
                        await handle_message(message, bot, allowed)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - переподключаемся
            log.warning("Соединение с RabbitMQ потеряно: %s — повтор через 5 с", exc)
            await asyncio.sleep(5)


async def main() -> None:
    settings = Settings()

    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    )

    if not settings.telegram_bot_token:
        log.error("TELEGRAM_BOT_TOKEN не задан — notifier не может отправлять сообщения")
        raise SystemExit(2)

    allowed = settings.allowed_user_id_set
    if allowed:
        log.info("Белый список получателей: %s", ", ".join(str(uid) for uid in sorted(allowed)))
    else:
        log.warning(
            "ALLOWED_USER_IDS не задан — notifier отправляет уведомления "
            "любому получателю из homehelper.notify."
        )

    bot = make_bot(settings.telegram_bot_token, settings.telegram_proxy, html=False)
    try:
        await consume_forever(settings, bot)
    finally:
        await bot.session.close()
        log.info("Notifier остановлен")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
