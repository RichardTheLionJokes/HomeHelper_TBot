"""Ручное чтение очереди — чтобы проверить топологию и retry без 1С.

    # прочитать одно сообщение и подтвердить
    docker compose run --rm --no-deps bot python -m tools.rmq_consume

    # прочитать и отклонить: сообщение уйдёт в homehelper.retry, вернётся через TTL
    docker compose run --rm --no-deps bot python -m tools.rmq_consume --action reject

    # посмотреть x-death (сколько было неудачных попыток)
    docker compose run --rm --no-deps bot python -m tools.rmq_consume --count 1
"""

from __future__ import annotations

import argparse
import asyncio
import json

import aio_pika

from bot.config import Settings
from bot.queue.topology import PROCESS_QUEUE


async def run(queue_name: str, count: int, action: str, timeout: float) -> int:
    settings = Settings()
    connection = await aio_pika.connect_robust(settings.rabbitmq_url)
    received = 0
    try:
        channel = await connection.channel()
        await channel.set_qos(prefetch_count=1)
        queue = await channel.declare_queue(queue_name, passive=True)

        async with queue.iterator(timeout=timeout) as iterator:
            async for message in iterator:
                received += 1
                headers = message.headers or {}
                deaths = headers.get("x-death") or []
                print(f"--- сообщение {received} ---")
                print(f"message_id: {message.message_id}")
                print(f"x-death: {json.dumps(deaths, ensure_ascii=False, default=str)}")
                try:
                    payload = json.loads(message.body)
                    print(json.dumps(payload, ensure_ascii=False, indent=2))
                except json.JSONDecodeError:
                    print(message.body[:500])

                if action == "reject":
                    # без requeue: сработает dead-letter и сообщение уйдёт в retry
                    await message.reject(requeue=False)
                    print(f"↩️  отклонено → dead-letter (попыток: {_attempts(deaths)})")
                else:
                    await message.ack()
                    print("✅ подтверждено (ack)")

                if received >= count:
                    break
    except TimeoutError:
        print(f"⏳ в очереди '{queue_name}' нет сообщений за {timeout:.0f} с")
        return 1
    finally:
        await connection.close()

    return 0 if received else 1


def _attempts(deaths: list[dict]) -> int:
    total = 0
    for entry in deaths:
        if entry.get("queue") == PROCESS_QUEUE and entry.get("reason") == "rejected":
            total = int(entry.get("count") or 0)
    return total


def main() -> None:
    parser = argparse.ArgumentParser(description="Прочитать сообщения из очереди RabbitMQ")
    parser.add_argument("--queue", default=PROCESS_QUEUE, help="имя очереди")
    parser.add_argument("--count", type=int, default=1, help="сколько сообщений прочитать")
    parser.add_argument(
        "--action",
        choices=("ack", "reject"),
        default="ack",
        help="ack — подтвердить, reject — отклонить (уйдёт в retry)",
    )
    parser.add_argument("--timeout", type=float, default=5.0, help="ожидание сообщения, секунд")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(run(args.queue, args.count, args.action, args.timeout)))


if __name__ == "__main__":
    main()
