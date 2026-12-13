from decimal import Decimal

import pytest

from bot.extractors.base import ExtractError, NoResult
from bot.extractors.qr import parse_check_response

# Реальный ответ proverkacheka: code=1 — успех, суммы в копейках.
RESPONSE = {
    "code": 1,
    "first": 1,
    "data": {
        "json": {
            "retailPlace": "Магнит",
            "user": "ООО «Магнит»",
            "dateTime": "2026-11-13T18:20:00",
            "totalSum": 36290,
            "items": [
                {"name": "Молоко 3,2%", "price": 8990, "quantity": 1, "sum": 8990},
                {"name": "Хлеб Бородинский", "price": 2700, "quantity": 2, "sum": 5400},
            ],
        }
    },
}


def test_parse_check_response() -> None:
    draft = parse_check_response(RESPONSE)

    assert draft.provider == "qr:proverkacheka"
    assert draft.merchant == "Магнит"
    assert draft.purchased_at is not None
    assert draft.purchased_at.year == 2026
    assert draft.total == Decimal("362.90")
    assert [item.name for item in draft.items] == ["Молоко 3,2%", "Хлеб Бородинский"]
    assert draft.items[1].qty == Decimal("2")
    assert draft.items[1].price == Decimal("27.00")
    assert draft.items[1].total == Decimal("54.00")


def test_parse_check_response_with_string_numbers() -> None:
    response = {
        "code": 1,
        "data": {
            "json": (
                '{"totalSum": "15050", "items": '
                '[{"name": "Кофе", "price": "7525", "quantity": "2", "sum": "15050"}]}'
            )
        },
    }
    draft = parse_check_response(response)

    assert draft.total == Decimal("150.50")
    assert draft.items[0].qty == Decimal("2")
    assert draft.items[0].price == Decimal("75.25")
    assert draft.items[0].total == Decimal("150.50")


def test_parse_check_response_accepts_code_one() -> None:
    """code=1 — штатный успех, а не ошибка."""
    draft = parse_check_response(RESPONSE)
    assert draft.items


def test_parse_check_response_error_message() -> None:
    with pytest.raises(ExtractError) as info:
        parse_check_response({"code": 3, "data": "Чек не найден"})

    assert "Чек не найден" in str(info.value)


def test_parse_check_response_not_authorized() -> None:
    body = {"code": 401, "data": "Не авторизован (не представился)."}

    with pytest.raises(ExtractError) as info:
        parse_check_response(body)

    assert "PROVERKACHEKA_TOKEN" in str(info.value)


def test_parse_check_response_without_items() -> None:
    with pytest.raises(ExtractError):
        parse_check_response({"code": 1, "data": {"json": {"items": []}}})


@pytest.mark.parametrize("qr_text", [None, ""])
def test_qr_provider_without_qr(qr_text: str | None) -> None:
    from bot.extractors.qr import ProverkachekaQr
    from bot.images import PreparedImage

    provider = ProverkachekaQr("token", timeout=1)
    image = PreparedImage(jpeg=b"", qr_text=qr_text, width=1, height=1, sha256="x")

    with pytest.raises(NoResult):
        import asyncio

        asyncio.run(provider.extract(image))
