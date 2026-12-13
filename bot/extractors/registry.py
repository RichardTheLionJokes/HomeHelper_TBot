"""Сборка реестра провайдеров из настроек."""

from __future__ import annotations

from ..config import Settings
from .base import Extractor
from .demo import DemoExtractor
from .qr import ProverkachekaQr
from .vlm import OpenAiCompatibleVlm


def build_registry(settings: Settings) -> dict[str, Extractor]:
    return {
        "qr": ProverkachekaQr(settings.proverkacheka_token, settings.qr_lookup_timeout),
        "vlm": OpenAiCompatibleVlm(
            settings.vlm_base_url,
            settings.vlm_api_key,
            settings.vlm_model,
            json_mode=settings.vlm_json_mode,
            timeout=settings.vlm_timeout,
            proxy=settings.vlm_proxy,
        ),
        "demo": DemoExtractor(),
    }
