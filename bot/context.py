"""Общие зависимости, доступные хендлерам как app=..."""

from __future__ import annotations

from dataclasses import dataclass

from .config import Settings
from .db import Database
from .extractors.base import Extractor
from .extractors.chain import ExtractorChain
from .queue.publisher import Publisher


@dataclass
class AppContext:
    settings: Settings
    db: Database
    registry: dict[str, Extractor]
    chain: ExtractorChain
    publisher: Publisher
