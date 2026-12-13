"""Заглушка для проверки UX и очереди без внешних сервисов."""

from __future__ import annotations

from datetime import datetime

from ..images import PreparedImage
from ..models import ReceiptDraft, ReceiptItem


class DemoExtractor:
    name = "demo"

    @property
    def enabled(self) -> bool:
        return True

    async def extract(self, image: PreparedImage) -> ReceiptDraft:
        items = [
            ReceiptItem(name="Молоко 3,2% 1 л", qty=1, price=89.90, total=89.90),
            ReceiptItem(name="Хлеб Бородинский", qty=1, price=54.00, total=54.00),
            ReceiptItem(name="Сыр Российский 200 г", qty=1, price=219.00, total=219.00),
        ]
        return ReceiptDraft(
            provider="demo",
            merchant="ДЕМО-МАГАЗИН",
            purchased_at=datetime.now(),
            items=items,
            total=362.90,
            confidence=1.0,
        )
