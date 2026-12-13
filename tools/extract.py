"""Отладка распознавания без Telegram.

    docker compose run --rm bot python -m tools.extract фото.jpg
    docker compose run --rm bot python -m tools.extract --qr-raw "t=20201017T1923&s=1498.00&fn=..."
    docker compose run --rm bot python -m tools.extract фото.jpg --chain qr,vlm
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from bot.config import Settings
from bot.extractors.chain import ChainFailed, ExtractorChain
from bot.extractors.registry import build_registry
from bot.formatting import format_receipt
from bot.images import PreparedImage, prepare


async def run(path: Path | None, chain_override: str | None, qr_raw: str | None) -> int:
    config = Settings()
    chain = ExtractorChain(build_registry(config), config.extractor_chain)

    if qr_raw:
        image = PreparedImage(jpeg=b"", qr_text=qr_raw, width=0, height=0, sha256="")
        print(f"QR (из строки): {qr_raw}")
    else:
        if path is None:
            print("укажите файл с фото или --qr-raw", file=sys.stderr)
            return 2
        image = prepare(path.read_bytes())
        print(f"файл: {path.name}, {image.width}x{image.height}, sha256={image.sha256[:12]}")
        print(f"QR: {image.qr_text or 'не найден'}")

    print(f"цепочка: {chain_override or chain.default_order}")
    print("-" * 40)

    try:
        draft, attempts = await chain.run(image, chain_override)
    except ChainFailed as exc:
        print("не удалось распознать:")
        for item in exc.attempts:
            print(f"  - {item}")
        return 1

    for item in attempts:
        print(f"пропущено: {item}")
    print(json.dumps(draft.model_dump(mode="json"), ensure_ascii=False, indent=2))
    print()
    print(format_receipt(draft, as_html=False))
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Распознать чек из файла")
    parser.add_argument("image", type=Path, nargs="?", default=None, help="путь к фото чека")
    parser.add_argument("--chain", dest="chain", default=None, help="например: qr,vlm или demo")
    parser.add_argument(
        "--qr-raw",
        dest="qr_raw",
        default=None,
        help="строка QR-кода (t=...&s=...&fn=...) вместо фото — удобно проверять токен",
    )
    args = parser.parse_args()

    if not args.qr_raw and (args.image is None or not args.image.exists()):
        print("файл не найден — укажите путь к фото или --qr-raw", file=sys.stderr)
        raise SystemExit(2)

    raise SystemExit(asyncio.run(run(args.image, args.chain, args.qr_raw)))


if __name__ == "__main__":
    main()
