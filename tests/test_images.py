import io

import qrcode
from PIL import Image

from bot.images import prepare

QR_RAW = "t=20261113T1820&s=362.90&fn=1234567890&i=12345&fp=678901234&n=1"


def make_photo(with_qr: bool) -> bytes:
    canvas = Image.new("RGB", (900, 900), "white")
    if with_qr:
        code = qrcode.make(QR_RAW).convert("RGB").resize((600, 600))
        canvas.paste(code, (150, 150))
    buffer = io.BytesIO()
    canvas.save(buffer, format="JPEG", quality=90)
    return buffer.getvalue()


def test_prepare_decodes_qr() -> None:
    image = prepare(make_photo(with_qr=True))

    assert image.qr_text is not None
    assert "fn=1234567890" in image.qr_text
    assert image.width <= 1800 and image.height <= 1800


def test_prepare_without_qr() -> None:
    image = prepare(make_photo(with_qr=False))

    assert image.qr_text is None
    assert image.jpeg.startswith(b"\xff\xd8")


def test_prepare_downscales_large_image() -> None:
    canvas = Image.new("RGB", (3000, 2000), "white")
    buffer = io.BytesIO()
    canvas.save(buffer, format="PNG")

    image = prepare(buffer.getvalue())

    assert image.width == 1800
    assert image.height == 1200
