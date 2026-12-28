"""The cover of a book (M33): one picture file in the project folder, as the author uploaded it.

One file whatever its format, so replacing it is one step; the content says which format it is.
The small version for the pages is made on request and kept in memory only."""

import io
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageOps
from pydantic import BaseModel

from app import jsonfile
from app.errors import bad_request, not_found
from app.projects import store as projects
from app.projects.store import COVER_FILE, cover_version

MAX_BYTES = 20 * 1024 * 1024
# KDP's rules for an eBook cover (help topic G200645690): at most 10,000 px on a side, at least
# 1,000 px high
MAX_SIDE = 10_000
SHOP_HEIGHT = 1_000
# Longest side of the small version: sharp at 240 px on a high-resolution screen
SMALL_SIDE = 480

# Pillow's names of the formats, also of a JPEG with a second picture inside (many phones)
SUFFIXES = {"JPEG": ".jpg", "MPO": ".jpg", "PNG": ".png"}
MEDIA_TYPES = {".jpg": "image/jpeg", ".png": "image/png"}
# What Pillow raises for a file that is none of these or is broken
UNREADABLE = (OSError, SyntaxError, ValueError, Image.DecompressionBombError)


class CoverInfo(BaseModel):
    """Size of a book's cover as it is shown, in pixels."""

    width: int
    height: int
    # Below the height a shop asks for
    small: bool


@dataclass
class Cover:
    content: bytes
    suffix: str

    @property
    def media_type(self) -> str:
        return MEDIA_TYPES[self.suffix]


def _open(content: bytes) -> Image.Image:
    """Reads only the header; the pixels follow when they are needed."""
    return Image.open(io.BytesIO(content), formats=("JPEG", "PNG"))


def _check(content: bytes) -> None:
    if len(content) > MAX_BYTES:
        raise bad_request("covers.too_large", max_mb=MAX_BYTES // (1024 * 1024))
    too_many = bad_request("covers.too_many_pixels", max=MAX_SIDE)
    try:
        image = _open(content)
    except Image.DecompressionBombError:
        raise too_many from None
    except UNREADABLE:
        raise bad_request("covers.invalid_type") from None
    with image:
        if max(image.size) > MAX_SIDE:
            raise too_many
        try:
            image.load()
        except UNREADABLE:
            raise bad_request("covers.damaged") from None


def save(slug: str, content: bytes) -> None:
    folder = projects.project_dir(slug)
    _check(content)
    jsonfile.write_bytes(folder / COVER_FILE, content)


def load(slug: str) -> Cover | None:
    """None without a cover, also if the file is no picture: it may come from an archive."""
    try:
        content = jsonfile.read_bytes(projects.project_dir(slug) / COVER_FILE)
        with _open(content) as image:
            return Cover(content, SUFFIXES[image.format or ""])
    except (*UNREADABLE, KeyError):
        return None


def info(slug: str) -> CoverInfo | None:
    cover = load(slug)
    if cover is None:
        return None
    with _open(cover.content) as image:
        width, height = image.size
        if image.getexif().get(0x0112, 1) >= 5:  # stored lying on its side
            width, height = height, width
    return CoverInfo(width=width, height=height, small=height < SHOP_HEIGHT)


def small(slug: str) -> bytes | None:
    """The whole picture as a JPEG for the pages."""
    folder = projects.project_dir(slug)
    try:
        return _small(folder / COVER_FILE, cover_version(folder))
    except UNREADABLE:
        return None


@lru_cache(maxsize=128)
def _small(path: Path, _version: str | None) -> bytes:
    with _open(jsonfile.read_bytes(path)) as image:
        image.draft("RGB", (2 * SMALL_SIDE, 2 * SMALL_SIDE))  # a large JPEG decodes faster
        picture = ImageOps.exif_transpose(image).convert("RGBA")
    picture.thumbnail((SMALL_SIDE, SMALL_SIDE))
    page = Image.new("RGB", picture.size, "white")
    page.paste(picture, mask=picture)
    out = io.BytesIO()
    page.save(out, "JPEG", quality=85)
    return out.getvalue()


def remove(slug: str) -> None:
    path = projects.project_dir(slug) / COVER_FILE
    try:
        jsonfile.retry(path.unlink)
    except FileNotFoundError:
        raise not_found("covers.not_found") from None
