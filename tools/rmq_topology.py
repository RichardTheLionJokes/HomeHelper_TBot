"""Создание и проверка топологии RabbitMQ.

    docker compose run --rm --no-deps bot python -m tools.rmq_topology
    docker compose run --rm --no-deps bot python -m tools.rmq_topology --status
    docker compose run --rm --no-deps bot python -m tools.rmq_topology --recreate
    docker compose run --rm --no-deps bot python -m tools.rmq_topology --purge

Обычный запуск идемпотентен: очереди создаются, если их нет, и не трогаются,
если аргументы совпадают. ``--recreate`` удаляет очереди со всеми сообщениями
(нужно один раз, если очередь была создана без dead-letter аргументов).
Он же удаляет старые имена ``receipts.*`` из ``LEGACY_QUEUES``.
"""

from __future__ import annotations

import argparse
import asyncio
import json
from typing import Any
from urllib.parse import quote, unquote, urlsplit

import aio_pika
import httpx

from bot.config import Settings
from bot.queue import topology


def amqp_credentials(url: str) -> tuple[str, str, str]:
    """Достаёт логин, пароль и vhost из amqp:// URL."""
    parts = urlsplit(url)
    login = unquote(parts.username or "guest")
    password = unquote(parts.password or "guest")
    path = parts.path
    vhost = unquote(path[1:]) if len(path) > 1 else "/"
    return login, password, vhost or "/"


async def declare(settings: Settings, *, recreate: bool, purge: bool) -> int:
    connection = await aio_pika.connect_robust(settings.rabbitmq_url)
    try:
        channel = await connection.channel()

        if recreate:
            # Сначала текущие имена, затем legacy: иначе после переименования
            # в брокере останутся очереди со старыми аргументами.
            names = list(dict.fromkeys((*topology.QUEUES, *topology.LEGACY_QUEUES)))
            for name in names:
                # queue.delete для несуществующей очереди не ошибка
                await channel.queue_delete(name)
                print(f"🗑  удалена (если была): {name}")

        try:
            names = await topology.declare_topology(channel)
        except Exception as exc:  # noqa: BLE001
            print(f"❌ Не удалось объявить топологию: {exc}")
            print(
                "   Скорее всего очередь уже существует с другими аргументами.\n"
                "   Проверьте: python -m tools.rmq_topology --status\n"
                "   Пересоздайте: python -m tools.rmq_topology --recreate"
            )
            return 1

        if purge:
            for name in topology.QUEUES:
                queue = await channel.declare_queue(name, passive=True)
                await queue.purge()
                print(f"🧹 очищена: {name}")

        print("✅ Топология готова:")
        for name, arguments in topology.QUEUES.items():
            args = json.dumps(arguments, ensure_ascii=False) if arguments else "—"
            print(f"   • {name:<18} args={args}")
        print(f"   очередей: {len(names)}")
        return 0
    finally:
        await connection.close()


async def show_status(settings: Settings) -> int:
    login, password, vhost = amqp_credentials(settings.rabbitmq_url)
    base = settings.rabbitmq_management_url.rstrip("/")

    print(f"Management API: {base} (vhost '{vhost}')")
    try:
        async with httpx.AsyncClient(
            base_url=base,
            auth=(login, password),
            timeout=10.0,
        ) as client:
            for name, expected in topology.QUEUES.items():
                response = await client.get(
                    f"/api/queues/{quote(vhost, safe='')}/{quote(name, safe='')}"
                )
                if response.status_code == 404:
                    print(f"❌ {name:<18} нет очереди")
                    continue
                if response.status_code != 200:
                    print(f"⚠️  {name:<18} HTTP {response.status_code}: {response.text[:120]}")
                    continue

                data: dict[str, Any] = response.json()
                # RabbitMQ 4 сам добавляет x-queue-type=classic — это не дрейф конфигурации
                actual_args = {
                    key: value
                    for key, value in (data.get("arguments") or {}).items()
                    if key != "x-queue-type"
                }
                messages = data.get("messages", data.get("messages_ready", 0))
                consumers = data.get("consumers", 0)
                matches = actual_args == expected
                mark = "✅" if matches else "⚠️ "
                print(
                    f"{mark} {name:<18} сообщений={messages:<4} "
                    f"консьюмеров={consumers:<3} args={json.dumps(actual_args, ensure_ascii=False)}"
                )
                if not matches:
                    print(
                        f"   ожидались args={json.dumps(expected, ensure_ascii=False)} — "
                        "очередь создана с другими параметрами, нужен --recreate"
                    )
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"⚠️  Management API недоступен ({exc}), проверяю через AMQP")

    connection = await aio_pika.connect_robust(settings.rabbitmq_url)
    try:
        for name, expected in topology.QUEUES.items():
            channel = await connection.channel()
            try:
                queue = await topology.require_queue(channel, name)
            except Exception:  # noqa: BLE001
                print(f"❌ {name:<18} нет очереди")
                continue
            declared = queue.declaration_result
            args = json.dumps(expected, ensure_ascii=False) if expected else "—"
            print(
                f"✅ {name:<18} сообщений={declared.message_count:<4} "
                f"консьюмеров={declared.consumer_count:<3} ожидаемые args={args}"
            )
        return 0
    finally:
        await connection.close()


async def run(args: argparse.Namespace) -> int:
    settings = Settings()
    if args.status:
        return await show_status(settings)
    return await declare(settings, recreate=args.recreate, purge=args.purge)


def main() -> None:
    parser = argparse.ArgumentParser(description="Топология RabbitMQ для чеков")
    parser.add_argument("--status", action="store_true", help="показать очереди и их аргументы")
    parser.add_argument(
        "--recreate",
        action="store_true",
        help="удалить очереди со всеми сообщениями и создать заново",
    )
    parser.add_argument("--purge", action="store_true", help="очистить очереди после создания")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(run(args)))


if __name__ == "__main__":
    main()
