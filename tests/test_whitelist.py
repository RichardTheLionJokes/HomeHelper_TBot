from types import SimpleNamespace
from typing import Any

from bot.config import Settings, parse_user_ids
from bot.middlewares.whitelist import WhitelistMiddleware


class FakeHandler:
    def __init__(self) -> None:
        self.calls = 0

    async def __call__(self, event: Any, data: dict[str, Any]) -> str:
        self.calls += 1
        return "ok"


def _update(user_id: int | None) -> SimpleNamespace:
    message = (
        SimpleNamespace(from_user=SimpleNamespace(id=user_id))
        if user_id is not None
        else None
    )
    return SimpleNamespace(message=message)


def test_parses_comma_separated() -> None:
    assert parse_user_ids(" 123 , 456 ,, ") == {123, 456}


def test_parses_semicolons_and_duplicates() -> None:
    assert parse_user_ids("123;456,123") == {123, 456}


def test_skips_garbage_values() -> None:
    assert parse_user_ids("123, abc, 456") == {123, 456}


def test_empty_value_means_empty_set() -> None:
    assert parse_user_ids("") == set()
    assert parse_user_ids(None) == set()


def test_settings_exposes_set() -> None:
    assert Settings(allowed_user_ids="42, 43").allowed_user_id_set == {42, 43}


async def test_allows_known_user() -> None:
    middleware = WhitelistMiddleware({123})
    handler = FakeHandler()

    result = await middleware(
        handler,
        _update(123),
        {"event_from_user": SimpleNamespace(id=123)},
    )

    assert result == "ok"
    assert handler.calls == 1


async def test_blocks_unknown_user() -> None:
    middleware = WhitelistMiddleware({123})
    handler = FakeHandler()

    result = await middleware(
        handler,
        _update(999),
        {"event_from_user": SimpleNamespace(id=999)},
    )

    assert result is None
    assert handler.calls == 0


async def test_falls_back_to_update_when_no_event_from_user() -> None:
    middleware = WhitelistMiddleware({123})
    handler = FakeHandler()

    result = await middleware(handler, _update(123), {})

    assert result == "ok"
    assert handler.calls == 1


async def test_blocks_update_without_author() -> None:
    middleware = WhitelistMiddleware({123})
    handler = FakeHandler()

    result = await middleware(handler, SimpleNamespace(), {})

    assert result is None
    assert handler.calls == 0
