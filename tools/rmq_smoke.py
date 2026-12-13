"""Проверка связки с RabbitMQ: кладёт тестовый чек в очередь.

    docker compose run --rm --no-deps bot python -m tools.rmq_topology
    docker compose run --rm --no-deps -e RABBITMQ_ENABLED=true bot python -m tools.rmq_smoke

Затем смотрите очередь в UI: http://localhost:15672 (homehelper / homehelper).
"""

from __future__ import annotations

import asyncio
import json
import uuid

from bot.config import Settings
from bot.queue.publisher import Publisher


async def run() -> int:
    settings = Settings()
    publisher = Publisher(settings.rabbitmq_url, settings.rabbitmq_queue, enabled=True)

    payload = {
        "receipt_uuid": str(uuid.uuid4()),
        "source": "rmq_smoke",
        "currency": "RUB",
        "total": 189.8,
        "items": [
            {"name": "Тестовый товар", "qty": 1, "price": 189.8, "sum": 189.8},
        ],
    }

    await publisher.start()
    try:
        published = await publisher.publish(payload)
    finally:
        await publisher.close()

    if published:
        print(f"✅ Сообщение подтверждено брокером, очередь: {settings.rabbitmq_queue}")
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    print("❌ Не удалось опубликовать сообщение. Проверьте RABBITMQ_URL и что rabbitmq запущен.")
    return 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run()))
