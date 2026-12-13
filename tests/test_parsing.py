from decimal import Decimal

import pytest

from bot.extractors.parsing import draft_from_llm, extract_json_object, parse_items_text


def test_extract_json_from_code_fence() -> None:
    text = 'Вот результат:\n```json\n{"items": [{"name": "Чай"}]}\n```'
    assert extract_json_object(text) == {"items": [{"name": "Чай"}]}


def test_extract_json_with_trailing_prose() -> None:
    assert extract_json_object('{"total": 10} надеюсь, помог') == {"total": 10}


def test_extract_json_raises_without_json() -> None:
    with pytest.raises(ValueError):
        extract_json_object("не могу разобрать фото")


def test_draft_from_llm_russian_keys() -> None:
    data = {
        "магазин": "Пятёрочка",
        "товары": [{"название": "Молоко 3,2%", "цена": "89,90", "количество": 1}],
        "итог": "89,90",
    }
    draft = draft_from_llm(data, provider="vlm:test")

    assert draft.merchant == "Пятёрочка"
    assert draft.total == Decimal("89.90")
    assert len(draft.items) == 1
    assert draft.items[0].name == "Молоко 3,2%"
    assert draft.items[0].total == Decimal("89.90")


def test_draft_from_llm_computes_line_sum() -> None:
    data = {"items": [{"name": "Сыр", "qty": 2, "price": 150}]}
    draft = draft_from_llm(data, provider="vlm:test")

    assert draft.items[0].total == Decimal("300.00")
    assert draft.total == Decimal("300.00")
    assert draft.is_balanced


def test_draft_from_llm_rejects_empty_items() -> None:
    with pytest.raises(ValueError):
        draft_from_llm({"items": []}, provider="vlm:test")


def test_parse_items_text_from_semicolon() -> None:
    items = parse_items_text("Молоко 3,2%; 89,90\nХлеб Бородинский; 54")

    assert [item.name for item in items] == ["Молоко 3,2%", "Хлеб Бородинский"]
    assert items[0].total == Decimal("89.90")
    assert items[1].total == Decimal("54.00")


def test_parse_items_text_from_plain_line() -> None:
    items = parse_items_text("- Сыр Российский 200 г 219,00\nмусор без цены")

    assert len(items) == 1
    assert items[0].name == "Сыр Российский 200 г"
    assert items[0].total == Decimal("219.00")
