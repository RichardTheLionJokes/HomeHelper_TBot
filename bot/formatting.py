"""Текстовая таблица «товар — стоимость» для Telegram."""

from __future__ import annotations

import html
from decimal import Decimal, ROUND_HALF_UP

from .models import MONEY, ReceiptDraft

NAME_WIDTH = 28
MONEY_WIDTH = 10
LINE_WIDTH = NAME_WIDTH + MONEY_WIDTH
SEPARATOR = "─" * LINE_WIDTH


def money_str(value: Decimal) -> str:
    quantized = Decimal(value).quantize(MONEY, rounding=ROUND_HALF_UP)
    negative = quantized < 0
    quantized = abs(quantized)
    whole, fraction = f"{quantized:.2f}".split(".")
    grouped = f"{int(whole):,}".replace(",", " ")
    return f"{'-' if negative else ''}{grouped},{fraction}"


def _fit(text: str, width: int) -> str:
    text = " ".join(text.split())
    if len(text) <= width:
        return text
    return text[: width - 1].rstrip() + "…"


def render_table(draft: ReceiptDraft) -> str:
    if not draft.items:
        return "Позиции не распознаны."

    rows = [f"{'Товар':<{NAME_WIDTH}}{'Сумма':>{MONEY_WIDTH}}", SEPARATOR]
    for item in draft.items:
        rows.append(
            f"{_fit(item.name, NAME_WIDTH):<{NAME_WIDTH}}{money_str(item.total):>{MONEY_WIDTH}}"
        )
    rows.append(SEPARATOR)
    rows.append(f"{'ИТОГО':<{NAME_WIDTH}}{money_str(draft.total):>{MONEY_WIDTH}}")
    return "\n".join(rows)


def format_receipt(draft: ReceiptDraft, *, as_html: bool = True) -> str:
    header: list[str] = []
    if draft.provider == "demo":
        header.append("⚠️ ДЕМО-ДАННЫЕ — это не ваш чек")
    title = draft.merchant or "Чек"
    if draft.purchased_at:
        title += f" · {draft.purchased_at:%d.%m.%Y %H:%M}"
    header.append(title)
    if draft.items and not draft.is_balanced:
        header.append("⚠️ Сумма позиций не совпадает с итогом чека")

    table = render_table(draft)
    if not as_html:
        return "\n".join(header) + "\n" + table
    return "\n".join(html.escape(line) for line in header) + "\n<pre>" + html.escape(table) + "</pre>"
