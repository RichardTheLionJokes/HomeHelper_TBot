"""Клавиатуры: инлайн-кнопки под сообщениями и постоянное меню в чате."""

from __future__ import annotations

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

# Подписи кнопок постоянного меню. Хендлеры сравнивают текст с этими
# константами, поэтому менять подпись нужно только здесь.
BTN_RECEIPT = "📷 Прислать чек"
BTN_SETTINGS = "⚙️ Настройки"
BTN_HELP = "❓ Помощь"


def main_kb() -> ReplyKeyboardMarkup:
    """Постоянное меню внизу чата: видно, что бот умеет."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_RECEIPT)],
            [KeyboardButton(text=BTN_SETTINGS), KeyboardButton(text=BTN_HELP)],
        ],
        resize_keyboard=True,
        input_field_placeholder="Фото чека или команда",
    )


def confirm_kb(receipt_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Всё верно", callback_data=f"rc:ok:{receipt_id}"),
                InlineKeyboardButton(text="✏️ Исправить", callback_data=f"rc:edit:{receipt_id}"),
            ],
            [InlineKeyboardButton(text="❌ Отмена", callback_data=f"rc:no:{receipt_id}")],
        ]
    )


def chains_kb(options: list[tuple[str, str]], current: str) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=("✅ " if value == current else "") + label,
                callback_data=f"st:{value}",
            )
        ]
        for value, label in options
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)
