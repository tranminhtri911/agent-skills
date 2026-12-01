"""Screenshots embedded in report.html as base64 data URIs, so the report is one file with no image references.

With Pillow installed, a screenshot wider than the maximum width is scaled down and re-encoded as WebP
(JPEG when this Pillow build has no WebP), which keeps text and the red frames readable at a fraction of the
PNG size. Without Pillow the original bytes are embedded unchanged: the project has no required dependency,
and a pure-Python resize of full screenshots is too slow and blurs small text.
"""

from __future__ import annotations

import base64
import importlib.util
import io
from dataclasses import dataclass
from pathlib import Path

DEFAULT_MAX_WIDTH = 1280  # px: a 1440 px desktop capture stays readable, frames and tags included
ENCODE_QUALITY = 82  # WebP/JPEG quality: lower values smear small Japanese text and amounts
MIME_BY_SUFFIX = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}


@dataclass
class EmbeddedImage:
    data_uri: str
    original_bytes: int
    embedded_bytes: int
    resized: bool


def pillow_available() -> bool:
    return importlib.util.find_spec("PIL") is not None


def _data_uri(mime: str, payload: bytes) -> str:
    return f"data:{mime};base64,{base64.b64encode(payload).decode('ascii')}"


def _shrink_with_pillow(original: bytes, max_width: int) -> tuple[str, bytes, bool] | None:
    """(mime, encoded bytes, resized) or None when Pillow cannot read the image."""
    from PIL import Image, UnidentifiedImageError, features

    try:
        with Image.open(io.BytesIO(original)) as source:
            image = source.convert("RGB")
    except (UnidentifiedImageError, OSError):
        return None
    resized = 0 < max_width < image.width
    if resized:
        height = max(1, round(image.height * max_width / image.width))
        image = image.resize((max_width, height), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    if features.check("webp"):
        image.save(buffer, format="WEBP", quality=ENCODE_QUALITY, method=6)
        mime = "image/webp"
    else:
        image.save(buffer, format="JPEG", quality=ENCODE_QUALITY, optimize=True)
        mime = "image/jpeg"
    return mime, buffer.getvalue(), resized


def embed_image(path: Path, max_width: int = DEFAULT_MAX_WIDTH, use_pillow: bool = True) -> EmbeddedImage:
    """Data URI of one screenshot: scaled to `max_width` (0 keeps the size) and re-encoded when Pillow is
    available; otherwise the file as it is. The smaller of re-encoded and original is kept."""
    original = path.read_bytes()
    mime = MIME_BY_SUFFIX.get(path.suffix.lower(), "application/octet-stream")
    if use_pillow and pillow_available():
        shrunk = _shrink_with_pillow(original, max_width)
        if shrunk and (shrunk[2] or len(shrunk[1]) < len(original)):
            shrunk_mime, payload, resized = shrunk
            return EmbeddedImage(_data_uri(shrunk_mime, payload), len(original), len(payload), resized)
    return EmbeddedImage(_data_uri(mime, original), len(original), len(original), False)
