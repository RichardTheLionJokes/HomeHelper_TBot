"""Приём фото, подтверждение и ручная правка позиций."""

from __future__ import annotations

import html
import json
import logging
import uuid

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from ..context import AppContext
from ..formatting import format_receipt
from ..images import prepare
from ..keyboards import confirm_kb
from ..models import ReceiptDraft, build_payload
from ..extractors.chain import ChainFailed
from ..extractors.parsing import parse_items_text

log = logging.getLogger(__name__)
router = Router(name="receipts")

PHOTO_PROMPT = "🔍 Разбираю изображение, это может занять до минуты…"


class EditItems(StatesGroup):
    waiting = State()


def _receipt_text(
    draft: ReceiptDraft,
    attempts: list[str],
    receipt_id: int,
    note: str | None = None,
) -> str:
    parts = [format_receipt(draft)]
    caption = f"Способ: <code>{html.escape(draft.provider)}</code> · запись №{receipt_id}"
    if attempts:
        caption += "\n<i>Пропущено: " + html.escape("; ".join(attempts)) + "</i>"
    if note:
        caption += f"\n{note}"
    parts.append(caption)
    return "\n\n".join(parts)


def _failure_text(attempts: list[str]) -> str:
    lines = "\n".join(f"• {html.escape(item)}" for item in attempts)
    return (
        "Не удалось распознать чек.\n\n"
        f"{lines}\n\n"
        "Сфотографируйте ровнее и без бликов, попробуйте другой способ в /settings "
        "или пришлите позиции вручную: <code>название; цена</code>."
    )


async def _process_image(
    message: Message,
    bot: Bot,
    app: AppContext,
    file_id: str,
) -> None:
    if message.from_user is None:
        return
    placeholder = await message.reply(PHOTO_PROMPT)

    try:
        stream = await bot.download(file_id)
        if stream is None:
            raise ValueError("Telegram вернул пустой файл")
        image = prepare(stream.read())
    except Exception:  # noqa: BLE001 - битый файл не должен ронять бота
        log.exception("Не удалось прочитать изображение")
        await placeholder.edit_text(
            "❌ Не удалось открыть изображение. Пришлите ещё раз, можно файлом без сжатия."
        )
        return

    order = await app.db.user_chain(message.from_user.id)
    try:
        draft, attempts = await app.chain.run(image, order)
    except ChainFailed as exc:
        await placeholder.edit_text(_failure_text(exc.attempts))
        return

    payload = build_payload(
        draft,
        receipt_uuid=str(uuid.uuid4()),
        user_id=message.from_user.id,
        file_id=file_id,
    )
    receipt = await app.db.create_receipt(
        user_id=message.from_user.id,
        payload=payload,
        provider=draft.provider,
        total=float(draft.total),
        file_id=file_id,
    )
    receipt_id = int(receipt["id"])
    await placeholder.edit_text(
        _receipt_text(draft, attempts, receipt_id),
        reply_markup=confirm_kb(receipt_id),
    )


@router.message(F.photo)
async def on_photo(message: Message, bot: Bot, app: AppContext) -> None:
    if not message.photo:
        return
    await _process_image(message, bot, app, message.photo[-1].file_id)


@router.message(F.document)
async def on_document(message: Message, bot: Bot, app: AppContext) -> None:
    document = message.document
    if document is None:
        return
    if not (document.mime_type or "").startswith("image/"):
        await message.reply("Пришлите фото чека или картинку файлом (JPEG/PNG).")
        return
    await _process_image(message, bot, app, document.file_id)


@router.callback_query(F.data.startswith("rc:"))
async def on_receipt_action(
    callback: CallbackQuery,
    app: AppContext,
    state: FSMContext,
) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 3 or not parts[2].isdigit():
        await callback.answer("Непонятная команда", show_alert=True)
        return

    action, receipt_id = parts[1], int(parts[2])
    receipt = await app.db.get_receipt(receipt_id)
    if receipt is None or int(receipt["user_id"]) != callback.from_user.id:
        await callback.answer("Запись не найдена", show_alert=True)
        return

    message = callback.message
    if message is None:
        await callback.answer()
        return

    if action == "no":
        if receipt["status"] == "cancelled":
            await callback.answer("Уже отменено")
            return
        await app.db.update_receipt(receipt_id, status="cancelled")
        await message.edit_text("❌ Чек отменён, никуда не отправлен.")
        await callback.answer()
        return

    if action == "edit":
        await state.set_state(EditItems.waiting)
        await state.update_data(receipt_id=receipt_id)
        await message.edit_reply_markup(reply_markup=None)
        await message.answer(
            "Пришлите позиции, по одной в строке:\n"
            "<code>Молоко 3,2%; 89,90</code>\n\n"
            "/cancel — отменить."
        )
        await callback.answer()
        return

    if action == "ok":
        if receipt["status"] in {"queued", "stored"}:
            await callback.answer("Этот чек уже отправлен")
            return
        payload = json.loads(receipt["payload"])
        published = await app.publisher.publish(payload)
        await app.db.update_receipt(receipt_id, status="queued" if published else "stored")
        await message.edit_reply_markup(reply_markup=None)
        if published:
            text = "✅ Чек ушёл в очередь RabbitMQ. Дальше его заберёт 1С."
        else:
            text = (
                "✅ Чек сохранён в базе (RabbitMQ выключен или недоступен). "
                "В очередь он не отправлен."
            )
        await message.answer(text)
        await callback.answer()


@router.message(EditItems.waiting, F.text, ~F.text.startswith("/"))
async def on_manual_items(
    message: Message,
    app: AppContext,
    state: FSMContext,
) -> None:
    data = await state.get_data()
    receipt_id = data.get("receipt_id")
    if message.from_user is None:
        await state.clear()
        return
    receipt = await app.db.get_receipt(int(receipt_id)) if receipt_id else None
    if receipt is None or int(receipt["user_id"]) != message.from_user.id:
        await state.clear()
        await message.answer("Черновик не найден — начните заново с фото чека.")
        return

    items = parse_items_text(message.text or "")
    if not items:
        await message.answer(
            "Не разобрал. Формат — по одной позиции в строке:\n"
            "<code>Молоко 3,2%; 89,90</code>"
        )
        return

    payload = json.loads(receipt["payload"])
    payload["items"] = [
        {
            "name": item.name,
            "qty": float(item.qty),
            "price": float(item.price),
            "sum": float(item.total),
        }
        for item in items
    ]
    payload["total"] = round(sum(float(item.total) for item in items), 2)
    payload["edited"] = True

    base_provider = str(receipt["provider"] or "manual").replace(":manual", "")
    draft = ReceiptDraft(
        provider=f"{base_provider}:manual",
        merchant=payload.get("merchant"),
        items=items,
        total=payload["total"],
    )
    await app.db.update_receipt(receipt_id, payload=payload, total=payload["total"])
    await state.clear()
    await message.answer(
        _receipt_text(draft, [], int(receipt_id), note="Позиции введены вручную."),
        reply_markup=confirm_kb(int(receipt_id)),
    )
