"""Выбор цепочки распознавания."""

from __future__ import annotations

import html

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from ..context import AppContext
from ..keyboards import BTN_SETTINGS, chains_kb

router = Router(name="settings")

PRESETS: list[tuple[str, str]] = [
    ("qr,vlm", "QR, затем нейросеть"),
    ("qr", "Только QR-код"),
    ("vlm", "Только нейросеть"),
    ("qr,demo", "QR, затем демо"),
    ("demo", "Только демо"),
]


def settings_text(app: AppContext, current: str) -> str:
    rows: list[str] = []
    for name, ready in app.chain.availability().items():
        provider = app.registry.get(name)
        target = ""
        if name == "vlm" and provider is not None:
            detail = getattr(provider, "target", "")
            if detail:
                target = f" — {html.escape(str(detail))}"
        status = "готов" if ready else "не настроен"
        rows.append(f"• <code>{name}</code> — {status}{target}")

    return (
        "<b>Способ распознавания</b>\n"
        f"Сейчас: <code>{html.escape(current)}</code>\n\n"
        + "\n".join(rows)
        + "\n\nПровайдеры пробуются по порядку, первый успешный побеждает."
    )


@router.message(Command("settings"))
@router.message(F.text == BTN_SETTINGS)
async def cmd_settings(message: Message, app: AppContext) -> None:
    current = await app.db.user_chain(message.from_user.id) or app.chain.default_order
    await message.answer(
        settings_text(app, current),
        reply_markup=chains_kb(PRESETS, current),
    )


@router.callback_query(F.data.startswith("st:"))
async def on_chain_selected(callback: CallbackQuery, app: AppContext) -> None:
    value = (callback.data or "")[3:]
    if value not in {option for option, _ in PRESETS}:
        await callback.answer("Неизвестный набор", show_alert=True)
        return

    await app.db.set_user_chain(callback.from_user.id, value)
    await callback.answer("Сохранено")
    if callback.message is not None:
        await callback.message.edit_text(
            settings_text(app, value),
            reply_markup=chains_kb(PRESETS, value),
        )
