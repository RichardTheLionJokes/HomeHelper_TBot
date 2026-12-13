"""QR-код чека → API проверки чеков (proverkacheka.com)."""

from __future__ import annotations

import json
import logging
from decimal import Decimal
from typing import Any

import httpx

from ..images import PreparedImage
from ..models import ReceiptDraft, ReceiptItem, money, to_decimal
from .base import ExtractError, NoResult, NotConfigured

log = logging.getLogger(__name__)

API_URL = "https://proverkacheka.com/api/v1/check/get"
PROVIDER_NAME = "qr:proverkacheka"

# API отдаёт суммы в копейках: price/sum/totalSum — целые числа.
KOPECKS = Decimal("100")


def _kopecks(value: Any) -> Decimal:
    """Копейки из API → рубли: 8990 → 89.90."""
    number = to_decimal(value)
    if number is None:
        return Decimal("0")
    return money(number / KOPECKS)


def _error_detail(code: Any, message: Any) -> str:
    detail = " ".join(str(message or "").split()) or f"код {code}"
    if code in (401, "401") or "авториз" in detail.lower():
        return "не авторизован, проверьте PROVERKACHEKA_TOKEN"
    return detail


def parse_check_response(response: dict[str, Any]) -> ReceiptDraft:
    """Разбирает ответ API в черновик чека. Вынесено отдельно ради тестов.

    Успех определяется наличием ``data.json``, а не кодом: proverkacheka
    отвечает ``code: 1``, когда чек найден, и сообщением в ``data`` при ошибке.
    """
    code = response.get("code", response.get("status"))
    data = response.get("data")
    message = response.get("message")

    if isinstance(data, str):
        message = data
        data = {}
    elif isinstance(data, dict):
        message = data.get("message") or message
    else:
        data = {}

    payload = data.get("json") if isinstance(data, dict) else None
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise ExtractError("сервис проверки чеков вернул не-JSON") from exc
    if not isinstance(payload, dict):
        # Данные без обёртки json (упрощённый ответ) либо ошибка сервиса.
        if isinstance(data, dict) and (data.get("items") or data.get("goods")):
            payload = data
        else:
            raise ExtractError(f"проверка чека: {_error_detail(code, message)}")

    raw_items = payload.get("items") or payload.get("goods") or []
    if not isinstance(raw_items, list):
        raise ExtractError("в ответе проверки чека нет списка позиций")

    items: list[ReceiptItem] = []
    for raw in raw_items:
        if not isinstance(raw, dict):
            continue
        name = raw.get("name") or raw.get("product")
        if not name:
            continue
        price = raw.get("price")
        total = raw.get("sum", raw.get("total"))
        quantity = raw.get("quantity", raw.get("qty"))
        if price is None and total is None:
            continue
        items.append(
            ReceiptItem(
                name=name,
                qty=quantity if quantity is not None else 1,
                price=_kopecks(price) if price is not None else 0,
                total=_kopecks(total) if total is not None else 0,
            )
        )

    if not items:
        raise ExtractError("в чеке не нашлось ни одной позиции")

    purchased_at = None
    raw_date = payload.get("dateTime") or payload.get("date")
    if raw_date:
        try:
            from datetime import datetime

            purchased_at = datetime.fromisoformat(str(raw_date))
        except ValueError:
            purchased_at = None

    return ReceiptDraft(
        provider=PROVIDER_NAME,
        merchant=payload.get("retailPlace") or payload.get("user"),
        purchased_at=purchased_at,
        items=items,
        total=_kopecks(payload.get("totalSum") or payload.get("total")),
        confidence=1.0,
    )


class ProverkachekaQr:
    name = "qr"

    def __init__(self, token: str, timeout: float = 30.0) -> None:
        self._token = (token or "").strip()
        self._timeout = timeout

    @property
    def enabled(self) -> bool:
        return bool(self._token)

    async def extract(self, image: PreparedImage) -> ReceiptDraft:
        if not image.qr_text:
            raise NoResult("QR-код на фото не найден")
        if not self._token:
            raise NotConfigured("QR найден, но PROVERKACHEKA_TOKEN не задан")

        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.post(
                    API_URL,
                    data={"token": self._token, "qrraw": image.qr_text},
                    headers={
                        "User-Agent": "HomeHelperReceiptBot/0.1",
                        "Accept": "application/json",
                    },
                )
        except httpx.HTTPError as exc:
            raise ExtractError(f"нет связи с сервисом проверки чеков: {exc}") from exc

        if response.status_code != 200:
            raise ExtractError(f"сервис проверки чеков ответил HTTP {response.status_code}")

        try:
            body = response.json()
        except ValueError as exc:
            raise ExtractError("сервис проверки чеков вернул не-JSON") from exc

        log.debug("proverkacheka: %s", str(body)[:500])
        return parse_check_response(body)
