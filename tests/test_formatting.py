from decimal import Decimal

from bot.formatting import LINE_WIDTH, format_receipt, money_str, render_table
from bot.models import ReceiptDraft, ReceiptItem


def make_draft(name: str = "Молоко 3,2% 1 л", price: str = "89.90") -> ReceiptDraft:
    item = ReceiptItem(name=name, qty=1, price=Decimal(price), total=Decimal(price))
    return ReceiptDraft(provider="demo", merchant="Магнит", items=[item], total=Decimal(price))


def test_money_str() -> None:
    assert money_str(Decimal("1234.5")) == "1 234,50"
    assert money_str(Decimal("-5")) == "-5,00"
    assert money_str(Decimal("0")) == "0,00"


def test_table_lines_have_equal_width() -> None:
    draft = make_draft(name="Очень длинное название товара " * 3, price="12345.67")
    widths = {len(line) for line in render_table(draft).splitlines()}

    assert widths == {LINE_WIDTH}


def test_table_contains_item_and_total() -> None:
    table = render_table(make_draft())

    assert "Молоко 3,2% 1 л" in table
    assert "89,90" in table
    assert "ИТОГО" in table


def test_format_receipt_escapes_html() -> None:
    draft = make_draft(name="Чай <зелёный> & Co")

    text = format_receipt(draft)

    assert "&lt;зелёный&gt;" in text
    assert "&amp;" in text
    assert text.count("<pre>") == 1


def test_format_receipt_warns_on_unbalanced_total() -> None:
    item = ReceiptItem(name="Чай", qty=1, price=100, total=100)
    draft = ReceiptDraft(provider="vlm:test", items=[item], total=100)
    draft.total = Decimal("150.00")

    assert "не совпадает" in format_receipt(draft)
