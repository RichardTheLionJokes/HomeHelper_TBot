from bot.queue import topology


def test_process_routes_rejected_to_retry() -> None:
    assert topology.PROCESS_ARGUMENTS["x-dead-letter-exchange"] == ""
    assert topology.PROCESS_ARGUMENTS["x-dead-letter-routing-key"] == topology.RETRY_QUEUE


def test_retry_returns_to_process_after_ttl() -> None:
    assert topology.RETRY_ARGUMENTS["x-message-ttl"] == topology.RETRY_TTL_MS
    assert topology.RETRY_ARGUMENTS["x-dead-letter-routing-key"] == topology.PROCESS_QUEUE
    assert topology.RETRY_TTL_MS > 0


def test_queues_declared_once() -> None:
    assert set(topology.QUEUES) == {
        "homehelper.receipts.process",
        "homehelper.retry",
        "homehelper.notify",
        "homehelper.failed",
    }
    assert topology.NOTIFY_ARGUMENTS == {}


def test_legacy_queue_names_are_not_declared() -> None:
    # Старые имена остаются только для удаления через --recreate.
    assert set(topology.QUEUES).isdisjoint(topology.LEGACY_QUEUES)


def test_failed_queue_is_parking_lot() -> None:
    # Ни TTL, ни dead-letter: сообщения лежат до ручного разбора.
    assert topology.FAILED_ARGUMENTS == {}
    assert "x-message-ttl" not in topology.FAILED_ARGUMENTS
    assert "x-dead-letter-routing-key" not in topology.FAILED_ARGUMENTS


def test_amqp_credentials_from_url() -> None:
    from tools.rmq_topology import amqp_credentials

    assert amqp_credentials("amqp://homehelper:secret@rabbitmq:5672/") == (
        "homehelper",
        "secret",
        "/",
    )
    assert amqp_credentials("amqp://user:p%40ss@host:5672/%2F") == ("user", "p@ss", "/")
