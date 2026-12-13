import json

import pytest

from bot.notifier import build_message, handle_message


def test_build_message_with_text() -> None:
    target = build_message(
        {
            "user_id": 123456789,
            "receipt_uuid": "abc",
            "status": "error",
            "text": "Не удалось провести чек",
        }
    )

    assert target == (123456789, "Не удалось провести чек")


def test_build_message_generates_default_text() -> None:
    user_id, text = build_message({"user_id": "42", "receipt_uuid": "abc", "status": "error"})

    assert user_id == 42
    assert "Не удалось" in text
    assert "abc" in text


def test_build_message_ok_status() -> None:
    _, text = build_message({"chat_id": 7, "status": "ok"})

    assert text.startswith("✅")


def test_build_message_universal_recipient() -> None:
    target = build_message({"source": "telegram", "recipient": "555", "status": "ok"})

    assert target is not None
    assert target[0] == 555


def test_build_message_uses_message_id() -> None:
    _, text = build_message({"user_id": 1, "status": "error", "message_id": "f0c1"})

    assert "f0c1" in text


@pytest.mark.parametrize("source", ["email", "1c", "sms"])
def test_build_message_skips_foreign_source(source: str) -> None:
    assert build_message({"source": source, "recipient": "user@example.com", "text": "x"}) is None


@pytest.mark.parametrize("payload", [{}, {"user_id": "not-a-number"}, {"user_id": 0}, {"text": "x"}])
def test_build_message_rejects_bad_payload(payload: dict) -> None:
    assert build_message(payload) is None


def test_build_message_truncates_long_text() -> None:
    _, text = build_message({"user_id": 1, "text": "я" * 10_000})

    assert len(text) == 4000


class FakeMessage:
    def __init__(self, payload: dict) -> None:
        self.body = json.dumps(payload).encode("utf-8")
        self.acked = 0

    async def ack(self) -> None:
        self.acked += 1


class FakeBot:
    def __init__(self) -> None:
        self.sent: list[tuple[int, str]] = []

    async def send_message(self, chat_id: int, text: str, **kwargs: object) -> None:
        self.sent.append((chat_id, text))


async def test_handle_message_sends_to_allowed_recipient() -> None:
    message = FakeMessage({"recipient": "42", "text": "ok"})
    bot = FakeBot()

    await handle_message(message, bot, {42})  # type: ignore[arg-type]

    assert bot.sent == [(42, "ok")]
    assert message.acked == 1


async def test_handle_message_drops_foreign_recipient() -> None:
    message = FakeMessage({"recipient": "999", "text": "ok"})
    bot = FakeBot()

    await handle_message(message, bot, {42})  # type: ignore[arg-type]

    assert bot.sent == []
    assert message.acked == 1


async def test_handle_message_without_whitelist_sends_any() -> None:
    message = FakeMessage({"recipient": "999", "text": "ok"})
    bot = FakeBot()

    await handle_message(message, bot, set())  # type: ignore[arg-type]

    assert bot.sent == [(999, "ok")]
    assert message.acked == 1
