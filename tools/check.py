"""Проверка окружения бота без запуска поллинга.

    docker compose run --rm --no-deps bot python -m tools.check

Показывает, задан ли токен, каким ботом он является, есть ли связь с Telegram
и что записано в белом списке. Запускать при остановленном боте: две сессии с
одним токеном мешают друг другу.
"""

from __future__ import annotations

import asyncio

from aiogram.exceptions import TelegramUnauthorizedError

from bot.config import Settings
from bot.extractors.chain import ExtractorChain
from bot.extractors.registry import build_registry
from bot.telegram import make_bot


async def run() -> int:
    settings = Settings()

    if not settings.telegram_bot_token:
        print("❌ TELEGRAM_BOT_TOKEN пуст: бот не сможет подключиться.")
        print("   Впишите токен от @BotFather в .env и пересоздайте контейнер.")
        return 2

    token_id = settings.telegram_bot_token.split(":", 1)[0]
    print(f"Токен задан, id бота из токена: {token_id}")
    if settings.telegram_proxy:
        print(f"Прокси для Telegram: {settings.telegram_proxy}")

    bot = make_bot(settings.telegram_bot_token, settings.telegram_proxy)
    try:
        me = await bot.get_me()
    except TelegramUnauthorizedError:
        print("❌ Telegram не принял токен (401 Unauthorized).")
        print("   Токен отозван или скопирован с ошибкой — возьмите новый у @BotFather.")
        return 3
    except Exception as exc:  # noqa: BLE001 - показываем класс ошибки как есть
        print(f"❌ Не удалось связаться с api.telegram.org: {type(exc).__name__}: {exc}")
        print("   Проверьте интернет, VPN/прокси и брандмауэр Docker.")
        print("   Если Telegram работает, а Bot API нет — задайте TELEGRAM_PROXY.")
        return 4
    finally:
        await bot.session.close()

    print(f"✅ Связь есть. Бот: @{me.username} (id={me.id}, {me.first_name}).")
    print(f"   Открывать: https://t.me/{me.username}")

    allowed = settings.allowed_user_id_set
    if not allowed:
        print("⚠️  ALLOWED_USER_IDS пуст — бот отвечает любому пользователю.")
    else:
        print("Белый список: " + ", ".join(str(uid) for uid in sorted(allowed)))
        if me.id in allowed:
            print(f"❌ В списке id самого бота ({me.id}), а нужен ваш user_id от @userinfobot.")
        print("   Ваш user_id должен быть в этом списке, иначе бот молча игнорирует.")

    registry = build_registry(settings)
    chain = ExtractorChain(registry, settings.extractor_chain)
    print(f"Цепочка распознавания: {settings.extractor_chain}")
    for name, ready in chain.availability().items():
        print(f"   {name}: {'готов' if ready else 'не настроен'}")

    print(f"RabbitMQ: {'включён' if settings.rabbitmq_enabled else 'выключен'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run()))
