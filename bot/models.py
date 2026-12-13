"""Модели чека и построение payload для 1С."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

MONEY = Decimal("0.01")
_CURRENCY_NOISE = ("₽", "руб.", "руб", "р.", "RUB", "rub")


def to_decimal(value: Any) -> Decimal | None:
    """Терпимо разбирает число: '1 234,56', '89.90', 89.9, '89,90 руб.'."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, (int, float)):
        return Decimal(str(value))

    text = str(value).strip().replace("\u00a0", " ").replace(" ", "")
    for noise in _CURRENCY_NOISE:
        text = text.replace(noise, "")
    text = text.replace(",", ".")
    if not text or text in {"-", ".", "+.?"}:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def money(value: Any = None) -> Decimal:
    number = to_decimal(value)
    if number is None:
        number = Decimal("0")
    return number.quantize(MONEY, rounding=ROUND_HALF_UP)


class ReceiptItem(BaseModel):
    name: str
    qty: Decimal = Decimal("1")
    price: Decimal = Decimal("0")
    total: Decimal = Decimal("0")

    @field_validator("name", mode="before")
    @classmethod
    def _clean_name(cls, value: Any) -> str:
        text = " ".join(str(value or "").split())
        return text[:300] or "Без названия"

    @field_validator("qty", mode="before")
    @classmethod
    def _clean_qty(cls, value: Any) -> Decimal:
        number = to_decimal(value)
        if number is None or number <= 0:
            return Decimal("1")
        return number

    @field_validator("price", "total", mode="before")
    @classmethod
    def _clean_money(cls, value: Any) -> Decimal:
        return money(value)

    @model_validator(mode="after")
    def _fill_missing(self) -> "ReceiptItem":
        if self.total == 0 and self.price > 0:
            self.total = money(self.price * self.qty)
        if self.price == 0 and self.total > 0:
            self.price = money(self.total / self.qty)
        return self


class ReceiptDraft(BaseModel):
    """Результат распознавания, до подтверждения пользователем."""

    provider: str = "unknown"
    merchant: str | None = None
    purchased_at: datetime | None = None
    currency: str = "RUB"
    items: list[ReceiptItem] = Field(default_factory=list)
    total: Decimal = Decimal("0")
    confidence: float | None = None

    @field_validator("merchant", mode="before")
    @classmethod
    def _clean_merchant(cls, value: Any) -> str | None:
        text = " ".join(str(value or "").split())
        return text[:200] or None

    @field_validator("currency", mode="before")
    @classmethod
    def _clean_currency(cls, value: Any) -> str:
        text = str(value or "").strip().upper()
        return text[:8] or "RUB"

    @field_validator("total", mode="before")
    @classmethod
    def _clean_total(cls, value: Any) -> Decimal:
        return money(value)

    @field_validator("confidence", mode="before")
    @classmethod
    def _clean_confidence(cls, value: Any) -> float | None:
        try:
            number = float(value)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return None
        return min(1.0, max(0.0, number))

    @model_validator(mode="after")
    def _fill_total(self) -> "ReceiptDraft":
        if self.total <= 0 and self.items:
            self.total = money(sum((item.total for item in self.items), Decimal("0")))
        return self

    @property
    def is_balanced(self) -> bool:
        computed = sum((item.total for item in self.items), Decimal("0"))
        return abs(money(computed) - self.total) <= MONEY


def build_payload(
    draft: ReceiptDraft,
    *,
    receipt_uuid: str,
    user_id: int,
    file_id: str | None = None,
) -> dict[str, Any]:
    """Плоский контракт с 1С: шапка + список 'товар — стоимость'."""
    return {
        "receipt_uuid": receipt_uuid,
        "source": "telegram",
        "user_id": user_id,
        "provider": draft.provider,
        "merchant": draft.merchant,
        "purchased_at": draft.purchased_at.isoformat() if draft.purchased_at else None,
        "currency": draft.currency,
        "total": float(draft.total),
        "items": [
            {
                "name": item.name,
                "qty": float(item.qty),
                "price": float(item.price),
                "sum": float(item.total),
            }
            for item in draft.items
        ],
        "telegram_file_id": file_id,
    }
