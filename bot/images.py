"""Подготовка фото: поворот по EXIF, ресайз, детектирование QR-кода."""

from __future__ import annotations

import hashlib
import io
import logging
from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image, ImageOps

log = logging.getLogger(__name__)

try:  # libzbar может отсутствовать в системе — тогда остаётся OpenCV
    from pyzbar.pyzbar import decode as _zbar_decode
except Exception:  # pragma: no cover - зависит от окружения
    _zbar_decode = None

MAX_SIDE = 1800
JPEG_QUALITY = 88


@dataclass(frozen=True)
class PreparedImage:
    jpeg: bytes
    qr_text: str | None
    width: int
    height: int
    sha256: str


def _decode_qr(image: Image.Image) -> str | None:
    gray = image.convert("L")

    if _zbar_decode is not None:
        try:
            for code in _zbar_decode(gray):
                if code.type == "QRCODE":
                    return code.data.decode("utf-8", "replace")
        except Exception as exc:  # pragma: no cover - защита от битых картинок
            log.debug("pyzbar не смог прочитать изображение: %s", exc)

    try:
        array = cv2.cvtColor(np.array(gray), cv2.COLOR_GRAY2BGR)
        text, _points, _straight = cv2.QRCodeDetector().detectAndDecode(array)
        if text:
            return text
    except Exception as exc:  # pragma: no cover
        log.debug("OpenCV QR не смог прочитать изображение: %s", exc)

    return None


def prepare(data: bytes, max_side: int = MAX_SIDE) -> PreparedImage:
    with Image.open(io.BytesIO(data)) as raw:
        image = ImageOps.exif_transpose(raw).convert("RGB")
        image.load()

    if max(image.size) > max_side:
        image.thumbnail((max_side, max_side), Image.LANCZOS)

    qr_text = _decode_qr(image)

    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    return PreparedImage(
        jpeg=buffer.getvalue(),
        qr_text=qr_text,
        width=image.width,
        height=image.height,
        sha256=hashlib.sha256(data).hexdigest(),
    )
