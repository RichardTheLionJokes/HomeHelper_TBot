"""Топология RabbitMQ — единственное место, где описаны очереди.

Правило: топологию объявляет **одна сторона** — скрипт ``tools.rmq_topology``
(у него есть права ``configure``). Бот, notifier и 1С только проверяют очередь
пассивно или читают из неё. Если объявить очередь повторно с другими
аргументами, брокер закроет канал с ошибкой ``406 PRECONDITION_FAILED``.

Схема::

    бот ──► homehelper.receipts.process ──► 1С (consumer, ack после записи в регистр)
                  │ reject
                  ▼
            homehelper.retry   (x-message-ttl, ждёт и возвращает)
                  │ TTL истёк
                  ▼
            homehelper.receipts.process

    1С ──► homehelper.failed   (парковка: принять не удалось)
    1С ──► homehelper.notify ──► notifier ──► Telegram
"""

from __future__ import annotations

from typing import Any

from aio_pika.abc import AbstractChannel, AbstractQueue

PROCESS_QUEUE = "homehelper.receipts.process"
RETRY_QUEUE = "homehelper.retry"
NOTIFY_QUEUE = "homehelper.notify"
FAILED_QUEUE = "homehelper.failed"

# Имена до D-018. Удаляются при `rmq_topology --recreate`, чтобы в брокере
# не оставалось двух наборов очередей. В обычной работе не используются.
LEGACY_QUEUES: tuple[str, ...] = (
    "receipts.process",
    "receipts.retry",
    "receipts.notify",
    "receipts.failed",
)

# Задержка перед повтором. Должна быть заметно больше интервала опроса очереди
# в 1С, иначе она ничего не задерживает (см. docs/1c.md).
RETRY_TTL_MS = 60_000

PROCESS_ARGUMENTS: dict[str, Any] = {
    "x-dead-letter-exchange": "",
    "x-dead-letter-routing-key": RETRY_QUEUE,
}

RETRY_ARGUMENTS: dict[str, Any] = {
    "x-message-ttl": RETRY_TTL_MS,
    "x-dead-letter-exchange": "",
    "x-dead-letter-routing-key": PROCESS_QUEUE,
}

# Уведомления не ретраятся: статус чека всё равно хранится в регистре 1С.
NOTIFY_ARGUMENTS: dict[str, Any] = {}

# Парковка: сюда 1С перекладывает сообщения, которые не удалось принять
# (битое тело, нет идентификатора, не пишется регистр после N попыток).
# Ни TTL, ни DLX: очередь хранит сообщения до ручного разбора.
FAILED_ARGUMENTS: dict[str, Any] = {}

QUEUES: dict[str, dict[str, Any]] = {
    PROCESS_QUEUE: PROCESS_ARGUMENTS,
    RETRY_QUEUE: RETRY_ARGUMENTS,
    NOTIFY_QUEUE: NOTIFY_ARGUMENTS,
    FAILED_QUEUE: FAILED_ARGUMENTS,
}


async def declare_topology(channel: AbstractChannel) -> list[str]:
    """Создаёт все очереди. Идемпотентно, если аргументы совпадают."""
    for name, arguments in QUEUES.items():
        await channel.declare_queue(name, durable=True, arguments=arguments or None)
    return list(QUEUES)


async def require_queue(channel: AbstractChannel, name: str) -> AbstractQueue:
    """Пассивная проверка: очередь должна существовать, но не создаётся."""
    return await channel.declare_queue(name, passive=True)
