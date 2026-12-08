import json
from pathlib import Path

from PIL import Image, ImageOps

PIXELS_PER_TOKEN = 32 * 32  # Qwen3-VL: 16-pixel patches merged 2x2


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load_dataset(folder):
    """Read <folder>/manifest.jsonl and make the image paths absolute."""
    folder = Path(folder)
    rows = read_jsonl(folder / "manifest.jsonl")
    for row in rows:
        row["image"] = str((folder / row["image"]).resolve())
    return rows


def load_image(path, max_image_tokens):
    """Open an image upright and shrink it to at most max_image_tokens * 32 * 32 pixels."""
    image = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    scale = (max_image_tokens * PIXELS_PER_TOKEN / (image.width * image.height)) ** 0.5
    if scale < 1:
        size = (max(32, int(image.width * scale)), max(32, int(image.height * scale)))
        image = image.resize(size, Image.Resampling.LANCZOS)
    return image
