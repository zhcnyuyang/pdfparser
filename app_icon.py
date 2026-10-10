from __future__ import annotations

from io import BytesIO
from pathlib import Path

from PIL import Image
from resvg_py import svg_to_bytes

ICON_FILE = Path(__file__).resolve().parent / "assets" / "icon.svg"


def load_icon() -> Image.Image:
    data = svg_to_bytes(svg_path=str(ICON_FILE), width=256, height=256)
    with Image.open(BytesIO(data)) as source:
        image = source.convert("RGBA")
    image.thumbnail((256, 256))
    canvas = Image.new("RGBA", (256, 256))
    canvas.alpha_composite(image, ((256 - image.width) // 2, (256 - image.height) // 2))
    return canvas
