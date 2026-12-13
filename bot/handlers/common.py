"""Команды, кнопки меню и ответ на всё непонятное."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from ..keyboards import BTN_HELP, BTN_RECEIPT, main_kb

router = Router(name="common")

WELCOME = (
    "<b>Привет!</b> Пришлите фото чека или слипа оплаты — я вытащу из него "
    "список покупок и цены, а после подтверждения отправлю данные в 1С.\n\n"
    "Кнопки внизу: «📷 Прислать чек» — как сфотографировать, "
    "«⚙️ Настройки» — чем распознавать, «❓ Помощь» — подсказка.\n"
    "Команды: /help, /settings, /cancel."
)

HELP = (
    "<b>Как пользоваться</b>\n\n"
    "1. Сфотографируйте чек целиком, чтобы были видны все строки и QR-код.\n"
    "2. Пришлите фото (или файл JPEG/PNG).\n"
    "3. Проверьте таблицу «товар — стоимость».\n"
    "4. «Всё верно» — чек уходит дальше, «Исправить» — пришлите позиции вручную.\n\n"
    "Ручной ввод: по одной позиции в строке, <code>название; цена</code>.\n\n"
    "Чек с QR-кодом разбирается точно — данные берутся из ОФД. "
    "Слип терминала распознаётся нейросетью, поэтому проверяйте суммы."
)

RECEIPT_HINT = (
    "📷 Пришлите фото чека — прямо в этот чат, вложением.\n\n"
    "• сфотографируйте чек целиком, без обрезанных строк;\n"
    "• ровно, без бликов и тени от телефона;\n"
    "• можно отправить и готовую картинку файлом (JPEG/PNG).\n\n"
    "QR-код на чеке желательно сохранить — по нему данные берутся из ОФД."
)


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    await message.answer(WELCOME, reply_markup=main_kb())


@router.message(Command("help"))
@router.message(F.text == BTN_HELP)
async def cmd_help(message: Message) -> None:
    await message.answer(HELP, reply_markup=main_kb())


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Отменено.", reply_markup=main_kb())


@router.message(F.text == BTN_RECEIPT)
async def on_receipt_button(message: Message) -> None:
    await message.answer(RECEIPT_HINT, reply_markup=main_kb())


@router.message(F.text)
async def on_text(message: Message) -> None:
    await message.answer(
        "Пришлите фото чека 📷 или посмотрите /help.",
        reply_markup=main_kb(),
    )
