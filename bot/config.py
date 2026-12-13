"""Настройки из переменных окружения и .env."""

from __future__ import annotations

import logging

from pydantic_settings import BaseSettings, SettingsConfigDict

log = logging.getLogger(__name__)


def parse_user_ids(value: str | None) -> set[int]:
    """Разбирает «123, 456» в {123, 456}; мусор пропускает с предупреждением."""
    ids: set[int] = set()
    for part in (value or "").replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            ids.add(int(part))
        except ValueError:
            log.warning("ALLOWED_USER_IDS: пропущено нечисловое значение %r", part)
    return ids


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    telegram_bot_token: str = ""
    # Прокси только для api.telegram.org: http://host:port или socks5://host:port.
    # Пусто — прямое подключение. В Docker прокси на хосте — host.docker.internal.
    telegram_proxy: str = ""
    # Белый список Telegram user_id через запятую: "123,456".
    # Пусто — бот отвечает всем (только для отладки).
    allowed_user_ids: str = ""
    log_level: str = "INFO"
    db_path: str = "/data/bot.db"

    # порядок провайдеров: qr, vlm, demo
    extractor_chain: str = "qr,demo"

    proverkacheka_token: str = ""
    qr_lookup_timeout: float = 30.0

    vlm_base_url: str = ""
    vlm_api_key: str = ""
    vlm_model: str = ""
    vlm_json_mode: bool = True
    vlm_timeout: float = 120.0
    vlm_proxy: str = ""

    rabbitmq_enabled: bool = False
    rabbitmq_url: str = "amqp://guest:guest@rabbitmq:5672/"
    rabbitmq_queue: str = "homehelper.receipts.process"
    rabbitmq_management_url: str = "http://rabbitmq:15672"

    @property
    def allowed_user_id_set(self) -> set[int]:
        """Разрешённые user_id; пустое множество — белый список выключен."""
        return parse_user_ids(self.allowed_user_ids)
