"""Общий интерфейс провайдеров."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from ..images import PreparedImage
from ..models import ReceiptDraft


class ExtractError(Exception):
    """Провайдер не смог разобрать изображение; можно пробовать следующий."""


class NoResult(ExtractError):
    """Провайдер включён, но ничего не нашёл (например, QR-код отсутствует)."""


class NotConfigured(ExtractError):
    """Провайдер не настроен: нет токена, ключа или модели."""


@runtime_checkable
class Extractor(Protocol):
    name: str

    @property
    def enabled(self) -> bool: ...

    async def extract(self, image: PreparedImage) -> ReceiptDraft: ...
