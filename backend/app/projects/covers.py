"""The cover of a book (M33): one picture file in the project folder, as the author uploaded it.

One file whatever its format, so replacing it is one step; the content says which format it is.
The small version for the pages is made on request and kept in memory only."""

import io
import logging
import struct
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import Image
from pydantic import BaseModel

from app import jsonfile
from app.errors import AppError, bad_request, conflict, not_found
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
UNREADABLE = (OSError, SyntaxError, ValueError, struct.error, Image.DecompressionBombError)

ORIENTATION = 0x0112
# How a picture with this orientation has to be turned
TURNS = {
    2: Image.Transpose.FLIP_LEFT_RIGHT,
    3: Image.Transpose.ROTATE_180,
    4: Image.Transpose.FLIP_TOP_BOTTOM,
    5: Image.Transpose.TRANSPOSE,
    6: Image.Transpose.ROTATE_270,
    7: Image.Transpose.TRANSVERSE,
    8: Image.Transpose.ROTATE_90,
}
# Parts of a JPEG that belong to the picture; any other may hold metadata, such as the place
JPEG_PARTS = {"APP0", "APP2", "APP14"}

# One picture at a time: a large one takes several hundred MB while it is read
_decoding = threading.Lock()
log = logging.getLogger(__name__)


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


@contextmanager
def _file_errors(slug: str) -> Iterator[None]:
    """A file that is there but cannot be reached is an error, never a missing cover."""
    try:
        yield
    except FileNotFoundError:
        raise
    except OSError as exc:
        log.warning("The cover file of %s cannot be used", slug, exc_info=True)
        title = projects.get_project(slug).title
        if isinstance(exc, PermissionError):
            raise conflict("covers.in_use", title=title) from exc
        raise AppError(500, "covers.file_error", title=title) from exc


def save(slug: str, content: bytes) -> None:
    projects.project_dir(slug)
    _check(content)
    # Again: a project that went meanwhile must not come back as a folder with only a cover
    folder = projects.project_dir(slug)
    with _file_errors(slug):
        jsonfile.write_bytes(folder / COVER_FILE, content)


def remove(slug: str) -> None:
    path = projects.project_dir(slug) / COVER_FILE
    try:
        with _file_errors(slug):
            jsonfile.retry(path.unlink)
    except FileNotFoundError:
        raise not_found("covers.not_found") from None


# --- Reading ------------------------------------------------------------------------


def _turn(image: Image.Image) -> Image.Transpose | None:
    """How the picture has to be turned to stand upright."""
    try:
        return TURNS.get(image.getexif().get(ORIENTATION))
    except Exception:  # Metadata of any program: whatever is wrong with it, the picture is fine
        return None


def _current[T](slug: str, read: Callable[[Path, str], T | None]) -> T | None:
    """`read` (cached) for the cover as it is now; None without one."""
    folder = projects.project_dir(slug)
    version = cover_version(folder)
    if version is None:
        return None
    try:
        with _decoding:
            return read(folder / COVER_FILE, version)
    except FileNotFoundError:
        return None


@lru_cache(maxsize=128)
def _inspect(path: Path, _version: str) -> tuple[str, CoverInfo] | None:
    """Suffix and size; None if the file is no complete picture: it may come from an archive."""
    content = jsonfile.read_bytes(path)
    try:
        with _open(content) as image:
            image.load()
            width, height = image.size
            if _turn(image) in (TURNS[5], TURNS[6], TURNS[7], TURNS[8]):  # lying on its side
                width, height = height, width
            info = CoverInfo(width=width, height=height, small=height < SHOP_HEIGHT)
            return SUFFIXES[image.format or ""], info
    except (*UNREADABLE, KeyError):
        return None


def has_cover(slug: str) -> bool:
    """Also if the file is in use at the moment."""
    try:
        return _current(slug, _inspect) is not None
    except OSError:
        return True


def info(slug: str) -> CoverInfo | None:
    with _file_errors(slug):
        found = _current(slug, _inspect)
    return found[1] if found else None


def load(slug: str) -> Cover | None:
    """The cover as uploaded."""
    path = projects.project_dir(slug) / COVER_FILE
    with _file_errors(slug):
        found = _current(slug, _inspect)
        if found is None:
            return None
        try:
            return Cover(jsonfile.read_bytes(path), found[0])
        except FileNotFoundError:
            return None


def small(slug: str) -> bytes | None:
    """The whole picture as a JPEG for the pages."""
    with _file_errors(slug):
        return _current(slug, _small)


@lru_cache(maxsize=128)
def _small(path: Path, _version: str) -> bytes | None:
    content = jsonfile.read_bytes(path)
    try:
        with _open(content) as image:
            return _shrink(image)
    except UNREADABLE:
        return None


def _shrink(image: Image.Image) -> bytes:
    image.draft("RGB", (2 * SMALL_SIDE, 2 * SMALL_SIDE))  # a large JPEG decodes faster
    image.load()
    turn = _turn(image)
    picture = image
    if image.mode in ("1", "P") or "transparency" in image.info:
        picture = image.convert("RGBA")  # these do not shrink well
    # First of all, as every other step needs memory for the whole picture
    picture.thumbnail((SMALL_SIDE, SMALL_SIDE))
    if picture.mode.startswith("I"):  # 16 bit per pixel: `convert` would cut off, not scale
        picture = picture.convert("I").point(lambda value: value / 256).convert("L")
    picture = picture.convert("RGBA")
    if turn is not None:
        picture = picture.transpose(turn)
    page = Image.new("RGB", picture.size, "white")
    page.paste(picture, mask=picture)
    out = io.BytesIO()
    page.save(out, "JPEG", quality=85)
    return out.getvalue()


# --- Publishing ---------------------------------------------------------------------


def for_book(slug: str) -> Cover | None:
    """The cover for an exported book: as uploaded, or a copy that stands upright and is without
    metadata, which may name the place where a photo was taken."""
    cover = load(slug)
    if cover is None:
        return None
    with _decoding, _open(cover.content) as image:
        image.load()
        turn = _turn(image)
        if turn is None and not _has_metadata(image):
            return cover
        return Cover(_clean_copy(image, turn), cover.suffix)


def _has_metadata(image: Image.Image) -> bool:
    if image.format == "PNG":
        return "exif" in image.info or bool(getattr(image, "text", None))
    parts = {name for name, _ in getattr(image, "applist", [])}
    return image.format != "JPEG" or not parts <= JPEG_PARTS


def _clean_copy(image: Image.Image, turn: Image.Transpose | None) -> bytes:
    # Pillow writes some of these by itself, so only what the colours need stays
    image.info = {k: v for k, v in image.info.items() if k in ("icc_profile", "transparency")}
    profile = image.info.get("icc_profile")
    out = io.BytesIO()
    if image.format == "PNG":
        picture = image if turn is None else image.transpose(turn)
        picture.save(out, "PNG", icc_profile=profile)
    elif turn is None and image.format == "JPEG":
        image.save(out, "JPEG", quality="keep", icc_profile=profile)  # compressed as before
    else:
        picture = image.copy() if turn is None else image.transpose(turn)
        picture.save(out, "JPEG", quality=95, subsampling=0, icc_profile=profile)
    return out.getvalue()
