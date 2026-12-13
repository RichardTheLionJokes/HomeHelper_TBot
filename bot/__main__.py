"""Точка входа: python -m bot."""

from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand

from .config import Settings
from .context import AppContext
from .db import Database
from .extractors.chain import ExtractorChain
from .extractors.registry import build_registry
from .handlers import common, receipts, settings as settings_handlers
from .middlewares.whitelist import WhitelistMiddleware
from .queue.publisher import Publisher
from .telegram import make_bot

log = logging.getLogger("homehelper")

# Пункт «☰» в чате с ботом: команды видны без чтения README.
COMMANDS = [
    BotCommand(command="start", description="Начать и показать кнопки"),
    BotCommand(command="help", description="Как прислать чек"),
    BotCommand(command="settings", description="Способ распознавания"),
    BotCommand(command="cancel", description="Отменить ручной ввод"),
]


async def main() -> None:
    config = Settings()

    logging.basicConfig(
        level=getattr(logging, config.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    )
    logging.getLogger("aiogram.event").setLevel(logging.WARNING)

    if not config.telegram_bot_token:
        log.error(
            "TELEGRAM_BOT_TOKEN не задан. Скопируйте .env.example в .env "
            "и вставьте токен от @BotFather."
        )
        raise SystemExit(2)

    db = Database(config.db_path)
    await db.connect()

    registry = build_registry(config)
    chain = ExtractorChain(registry, config.extractor_chain)
    publisher = Publisher(config.rabbitmq_url, config.rabbitmq_queue, config.rabbitmq_enabled)
    await publisher.start()

    app = AppContext(
        settings=config,
        db=db,
        registry=registry,
        chain=chain,
        publisher=publisher,
    )

    bot = make_bot(config.telegram_bot_token, config.telegram_proxy)
    dispatcher = Dispatcher(storage=MemoryStorage())
    dispatcher["app"] = app

    allowed = config.allowed_user_id_set
    if allowed:
        dispatcher.update.outer_middleware(WhitelistMiddleware(allowed))
        log.info("Белый список: %s", ", ".join(str(uid) for uid in sorted(allowed)))
    else:
        log.warning(
            "ALLOWED_USER_IDS не задан — бот отвечает любому пользователю. "
            "Для личного бота укажите свой user_id (см. .env.example)."
        )

    dispatcher.include_routers(
        settings_handlers.router,
        receipts.router,
        common.router,
    )

    log.info(
        "Бот запущен. Цепочка: %s. RabbitMQ: %s",
        config.extractor_chain,
        "включён" if config.rabbitmq_enabled else "выключен",
    )

    try:
        await bot.delete_webhook(drop_pending_updates=False)
        # Сеть — не повод не стартовать: поллинг сам повторяет попытки.
        try:
            await bot.set_my_commands(COMMANDS)
        except Exception:  # noqa: BLE001
            log.warning("Не удалось обновить меню команд", exc_info=True)
        try:
            me = await bot.get_me()
            log.info("Откройте https://t.me/%s и нажмите «Запустить»", me.username)
            if allowed and me.id in allowed:
                log.warning(
                    "ALLOWED_USER_IDS содержит id самого бота (%s), а нужен ваш user_id",
                    me.id,
                )
        except Exception as exc:  # noqa: BLE001
            log.error(
                "Нет связи с api.telegram.org (%s). Бот будет повторять попытки. "
                "Проверьте VPN/прокси и TELEGRAM_PROXY; диагностика: "
                "python -m tools.check",
                exc,
            )
        await dispatcher.start_polling(bot)
    finally:
        await publisher.close()
        await db.close()
        await bot.session.close()
        log.info("Бот остановлен")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
