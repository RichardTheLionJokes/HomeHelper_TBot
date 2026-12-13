from typing import Any

import pytest

from bot.extractors.base import NoResult
from bot.extractors.chain import ChainFailed, ExtractorChain
from bot.models import ReceiptDraft, ReceiptItem

DRAFT = ReceiptDraft(
    provider="test",
    items=[ReceiptItem(name="Чай", qty=1, price=100, total=100)],
    total=100,
)


class FakeProvider:
    def __init__(
        self,
        name: str,
        *,
        enabled: bool = True,
        result: ReceiptDraft | None = None,
        error: Exception | None = None,
    ) -> None:
        self.name = name
        self.enabled = enabled
        self.calls = 0
        self._result = result
        self._error = error

    async def extract(self, image: Any) -> ReceiptDraft:
        self.calls += 1
        if self._error is not None:
            raise self._error
        assert self._result is not None
        return self._result


async def test_falls_back_to_next_provider() -> None:
    qr = FakeProvider("qr", error=NoResult("QR-код на фото не найден"))
    vlm = FakeProvider("vlm", result=DRAFT)
    chain = ExtractorChain({"qr": qr, "vlm": vlm}, "qr,vlm")

    draft, attempts = await chain.run(None)  # type: ignore[arg-type]

    assert draft is DRAFT
    assert qr.calls == 1
    assert vlm.calls == 1
    assert attempts and "QR-код на фото не найден" in attempts[0]


async def test_skips_disabled_provider() -> None:
    qr = FakeProvider("qr", enabled=False, result=DRAFT)
    vlm = FakeProvider("vlm", result=DRAFT)
    chain = ExtractorChain({"qr": qr, "vlm": vlm}, "qr,vlm")

    draft, attempts = await chain.run(None)  # type: ignore[arg-type]

    assert draft is DRAFT
    assert qr.calls == 0
    assert "не настроен" in attempts[0]


async def test_order_override() -> None:
    qr = FakeProvider("qr", result=DRAFT)
    demo = FakeProvider("demo", result=DRAFT)
    chain = ExtractorChain({"qr": qr, "demo": demo}, "qr,demo")

    await chain.run(None, "demo")  # type: ignore[arg-type]

    assert demo.calls == 1
    assert qr.calls == 0


async def test_raises_when_all_providers_fail() -> None:
    chain = ExtractorChain({"qr": FakeProvider("qr", error=NoResult("нет QR"))}, "qr")

    with pytest.raises(ChainFailed) as info:
        await chain.run(None)  # type: ignore[arg-type]

    assert "нет QR" in info.value.attempts[0]


async def test_unknown_provider_is_reported() -> None:
    chain = ExtractorChain({"demo": FakeProvider("demo", result=DRAFT)}, "nope,demo")

    draft, attempts = await chain.run(None)  # type: ignore[arg-type]

    assert draft is DRAFT
    assert "неизвестный" in attempts[0]
