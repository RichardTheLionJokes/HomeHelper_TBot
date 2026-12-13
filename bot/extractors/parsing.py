"""Разбор ответов моделей и ручного ввода."""

from __future__ import annotations

import json
import re
from datetime import datetime
from decimal import Decimal
from typing import Any

from ..models import ReceiptDraft, ReceiptItem, money, to_decimal

_FENCE_RE = re.compile(r"^```[a-zA-Z]*\s*")
_PRICE_RE = re.compile(
    r"^(?P<name>.*?)\s+(?P<price>[\d\s\u00a0]*\d(?:[.,]\d{1,2})?)\s*(?:₽|руб\.?|р\.?)?$"
)


def extract_json_object(text: str) -> dict[str, Any]:
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        cleaned = _FENCE_RE.sub("", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)

    try:
        data = json.loads(cleaned)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass

    start = cleaned.find("{")
    if start < 0:
        raise ValueError("в ответе модели нет JSON-объекта")
    try:
        data, _end = json.JSONDecoder().raw_decode(cleaned[start:])
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON модели невалиден: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("ожидался JSON-объект")
    return data


def _first(data: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = data.get(key)
        if value not in (None, "", [], {}):
            return value
    return None


def _parse_datetime(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError:
        return None


def draft_from_llm(data: dict[str, Any], provider: str) -> ReceiptDraft:
    raw_items = _first(data, "items", "товары", "products", "lines")
    if not isinstance(raw_items, list):
        raise ValueError("модель не вернула список позиций")

    items: list[ReceiptItem] = []
    for raw in raw_items:
        if not isinstance(raw, dict):
            continue
        name = _first(raw, "name", "title", "название", "product")
        if not name:
            continue
        price = _first(raw, "price", "unit_price", "цена")
        total = _first(raw, "total", "sum", "сумма", "amount", "cost")
        qty = _first(raw, "qty", "quantity", "количество", "кол-во")
        if price is None and total is None:
            continue
        items.append(
            ReceiptItem(
                name=name,
                qty=qty if qty is not None else 1,
                price=price if price is not None else 0,
                total=total if total is not None else 0,
            )
        )

    if not items:
        raise ValueError("модель не нашла ни одной позиции в чеке")

    return ReceiptDraft(
        provider=provider,
        merchant=_first(data, "merchant", "store", "shop", "магазин"),
        purchased_at=_parse_datetime(_first(data, "purchased_at", "datetime", "date", "дата")),
        currency=_first(data, "currency", "валюта") or "RUB",
        items=items,
        total=_first(data, "total", "total_sum", "итог", "сумма") or 0,
        confidence=_first(data, "confidence", "уверенность"),
    )


def parse_items_text(text: str) -> list[ReceiptItem]:
    """Ручной ввод: по строке на позицию, 'название; цена' или 'название 199,90'."""
    items: list[ReceiptItem] = []
    for raw_line in (text or "").splitlines():
        line = raw_line.strip().lstrip("-—•*").strip()
        if not line:
            continue

        if re.search(r"[;|\t]", line):
            name, price_text = re.split(r"[;|\t]", line, maxsplit=1)
        else:
            match = _PRICE_RE.match(line)
            if not match:
                continue
            name, price_text = match.group("name"), match.group("price")

        price = to_decimal(price_text)
        if price is None or price < 0:
            continue
        items.append(
            ReceiptItem(name=name.strip(), qty=Decimal("1"), price=money(price), total=money(price))
        )
    return items
