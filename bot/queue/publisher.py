"""Публикация в очередь с подтверждением доставки.

Надёжность держится на трёх вещах:
  * publisher confirms — publish() возвращает True только когда брокер подтвердил;
  * durable queue + persistent message — сообщение переживает рестарт брокера;
  * receipt_uuid в message_id — 1С сможет отсеять дубли при повторной отправке.

Очередь здесь **не создаётся**: топологию объявляет tools.rmq_topology.
Мы только пассивно проверяем, что она существует, и публикуем с mandatory.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from aio_pika import DeliveryMode, Message, connect_robust
from aio_pika.abc import AbstractRobustChannel, AbstractRobustConnection

from .topology import PROCESS_QUEUE, require_queue

log = logging.getLogger(__name__)


class Publisher:
    def __init__(
        self,
        url: str,
        queue_name: str = PROCESS_QUEUE,
        enabled: bool = False,
    ) -> None:
        self._url = url
        self._queue_name = queue_name
        self._enabled = enabled
        self._connection: AbstractRobustConnection | None = None
        self._channel: AbstractRobustChannel | None = None

    @property
    def enabled(self) -> bool:
        return self._enabled

    async def start(self) -> None:
        if not self._enabled:
            log.info("RabbitMQ отключён (RABBITMQ_ENABLED=false) — чеки останутся в SQLite")
            return
        try:
            await self._connect()
        except Exception as exc:  # noqa: BLE001 - бот должен работать и без брокера
            log.warning("RabbitMQ недоступен (%s) — чеки будут сохраняться в SQLite", exc)

    async def _connect(self) -> None:
        connection = await connect_robust(self._url)
        try:
            channel = await connection.channel(publisher_confirms=True)
            try:
                await require_queue(channel, self._queue_name)
            except Exception as exc:
                raise RuntimeError(
                    f"очередь '{self._queue_name}' не найдена — объявите топологию: "
                    "docker compose run --rm --no-deps bot python -m tools.rmq_topology"
                ) from exc
        except Exception:
            await connection.close()
            raise

        self._connection = connection
        self._channel = channel
        log.info("RabbitMQ: очередь '%s' найдена", self._queue_name)

    async def publish(self, payload: dict[str, Any]) -> bool:
        if not self._enabled:
            return False

        receipt_uuid = str(payload.get("receipt_uuid") or "")
        message = Message(
            body=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            content_type="application/json",
            delivery_mode=DeliveryMode.PERSISTENT,
            message_id=receipt_uuid or None,
            correlation_id=receipt_uuid or None,
            app_id="homehelper-bot",
            type="receipt",
        )

        for attempt in (1, 2):
            try:
                if self._channel is None or self._channel.is_closed:
                    await self._connect()
                channel = self._channel
                if channel is None:  # pragma: no cover
                    return False
                # mandatory=True: если очередь исчезла, publish не «проглотится» молча
                await channel.default_exchange.publish(
                    message,
                    routing_key=self._queue_name,
                    mandatory=True,
                )
                log.info("Чек %s отправлен в очередь %s", receipt_uuid, self._queue_name)
                return True
            except Exception as exc:  # noqa: BLE001
                log.warning("Публикация в RabbitMQ не удалась (попытка %s): %s", attempt, exc)
                if self._connection is not None and not self._connection.is_closed:
                    try:
                        await self._connection.close()
                    except Exception:  # noqa: BLE001 - закрываем «по возможности»
                        pass
                self._connection = None
                self._channel = None
        return False

    async def close(self) -> None:
        if self._connection is not None and not self._connection.is_closed:
            await self._connection.close()
        self._connection = None
        self._channel = None
