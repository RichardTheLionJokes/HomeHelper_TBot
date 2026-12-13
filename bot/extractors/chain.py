"""Цепочка провайдеров: qr → vlm → demo."""

from __future__ import annotations

import logging
from collections.abc import Mapping

from ..images import PreparedImage
from ..models import ReceiptDraft
from .base import ExtractError, Extractor, NoResult, NotConfigured

log = logging.getLogger(__name__)


def parse_order(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip().lower() for part in value.split(",") if part.strip()]


class ChainFailed(Exception):
    def __init__(self, attempts: list[str]) -> None:
        self.attempts = attempts
        super().__init__("; ".join(attempts))


class ExtractorChain:
    def __init__(self, registry: Mapping[str, Extractor], default_order: str) -> None:
        self._registry = dict(registry)
        self._default_order = default_order or "qr,demo"

    @property
    def default_order(self) -> str:
        return self._default_order

    @property
    def names(self) -> list[str]:
        return list(self._registry)

    def availability(self) -> dict[str, bool]:
        return {name: provider.enabled for name, provider in self._registry.items()}

    async def run(
        self,
        image: PreparedImage,
        order: str | None = None,
    ) -> tuple[ReceiptDraft, list[str]]:
        """Возвращает первый успешный результат и список причин неудач предыдущих."""
        names = parse_order(order) or parse_order(self._default_order) or ["qr", "demo"]
        attempts: list[str] = []

        for name in names:
            provider = self._registry.get(name)
            if provider is None:
                attempts.append(f"{name}: неизвестный способ распознавания")
                continue
            if not provider.enabled:
                attempts.append(f"{name}: не настроен")
                continue
            try:
                draft = await provider.extract(image)
            except (NoResult, NotConfigured) as exc:
                attempts.append(f"{name}: {exc}")
                continue
            except ExtractError as exc:
                log.info("Провайдер %s не справился: %s", name, exc)
                attempts.append(f"{name}: {exc}")
                continue
            except Exception as exc:  # noqa: BLE001 - один провайдер не должен ломать цепочку
                log.exception("Провайдер %s упал с ошибкой", name)
                attempts.append(f"{name}: сбой ({type(exc).__name__})")
                continue
            return draft, attempts

        raise ChainFailed(attempts)
