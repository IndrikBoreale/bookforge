"""Covers (M33) that are damaged, locked or carry metadata, and what the exports make of them."""

import errno
import io
import re
import struct
import threading
import time
import zipfile
from pathlib import Path

import pytest
from PIL import Image, ImageChops, ImageStat

from app import jsonfile
from app.projects import covers
from app.projects import store as projects
from tests.helpers.book import make_book
from tests.helpers.covers import add_cover, cover_of, opened, picture, upload
from tests.helpers.files import lock_reads, record_pauses

RED = picture(colour=(150, 40, 40))
BLUE = picture(colour=(30, 60, 160), fmt="JPEG")
TIFF = b"Exif\0\0MM\0*\0\0\0\x08"
ORIENTATION_AS_TEXT = TIFF + struct.pack(">HHHI4sI", 1, 0x0112, 2, 2, b"6\0\0\0", 0)
BROKEN_EXIF = {
    "no header": b"Exif\0\0garbage",
    "cut off": b"Exif\0\0II*\0",
    "orientation as text": ORIENTATION_AS_TEXT,
}


def code(response) -> str:
    return response.json()["detail"]["code"]


def info(client, slug: str) -> dict | None:
    return client.get(f"/api/projects/{slug}/cover/info").json()


def stored(slug: str) -> Path:
    return projects.project_dir(slug) / projects.COVER_FILE


# --- Export -------------------------------------------------------------------------


@pytest.fixture
def ready(client, project) -> str:
    slug = project["slug"]
    client.patch(f"/api/projects/{slug}", json={"book": {"author": "Ada"}})
    make_book(client, slug, [("Das Licht", "Der Wind war kalt.")])
    return slug


def notes(client, slug: str) -> list[str]:
    """How the preflight mentions the missing cover; it never stops the export."""
    result = client.get(f"/api/projects/{slug}/book/preflight").json()
    assert result["ok"] is True
    return [i["severity"] for i in result["items"] if i["code"] == "export.no_cover"]


def exports_work(client, slug: str) -> None:
    for fmt in ("docx", "epub", "md"):
        response = client.post(f"/api/projects/{slug}/book/export/{fmt}")
        assert response.status_code == 200, response.text


def epub(client, slug: str) -> zipfile.ZipFile:
    response = client.post(f"/api/projects/{slug}/book/export/epub")
    assert response.status_code == 200, response.text
    return zipfile.ZipFile(io.BytesIO(response.content))


def embedded(client, slug: str) -> tuple[bytes, str, str]:
    """The cover image of the EPUB, its media type and the first page."""
    book = epub(client, slug)
    opf_name = next(n for n in book.namelist() if n.endswith(".opf"))
    folder, opf = opf_name.rpartition("/")[0], book.read(opf_name).decode()
    item = re.search(r'<item[^>]*properties="cover-image"[^>]*>', opf)[0]
    first = re.search(r'<itemref idref="([^"]+)"', opf)[1]
    page = re.search(rf'<item[^>]*id="{first}"[^>]*href="([^"]+)"', opf)[1]
    href = re.search(r'href="([^"]+)"', item)[1]
    media = re.search(r'media-type="([^"]+)"', item)[1]
    text = book.read(f"{folder}/{page}").decode()
    assert href.rpartition("/")[2] in text
    return book.read(f"{folder}/{href}"), media, text


@pytest.mark.parametrize(("content", "media"), [(RED, "image/png"), (BLUE, "image/jpeg")])
def test_the_epub_has_the_cover_as_image_and_first_page(client, ready, content, media):
    add_cover(client, ready, content)
    assert embedded(client, ready)[:2] == (content, media)


def test_without_a_cover_the_export_works_and_the_preflight_says_so(client, ready):
    assert notes(client, ready) == ["warning"]
    book = epub(client, ready)
    assert "cover-image" not in next(
        book.read(n).decode() for n in book.namelist() if n.endswith(".opf")
    )
    add_cover(client, ready, RED)
    assert notes(client, ready) == []


def test_the_epub_gets_a_turned_copy_without_the_place(client, ready):
    exif = Image.Exif()
    exif[0x0112] = 6  # stored lying on its side
    exif.get_ifd(0x8825).update({1: "N", 2: (59.0, 1.0, 2.0)})
    photo = picture(1280, 800, fmt="JPEG", exif=exif, icc_profile=b"profile", xmp=b"<gps/>")
    add_cover(client, ready, photo)
    content, media, page = embedded(client, ready)
    image = opened(content)
    assert media == "image/jpeg" and image.size == (800, 1280)
    assert 'viewBox="0 0 800 1280"' in page
    assert dict(image.getexif()) == {} and b"<gps/>" not in content and b"Exif" not in content
    assert image.info["icc_profile"] == b"profile"
    # The upper half as stored is the right half once turned
    assert image.getpixel((750, 640))[0] < 180 and min(image.getpixel((50, 640))) > 240
    assert cover_of(client, ready) == photo


@pytest.mark.parametrize("fmt", ["PNG", "JPEG"])
def test_an_upright_picture_loses_only_its_metadata(client, ready, fmt):
    exif = Image.Exif()
    exif[0x010E] = "Zuhause"
    add_cover(client, ready, picture(fmt=fmt, exif=exif))
    content = embedded(client, ready)[0]
    assert b"Zuhause" not in content
    before, after = opened(picture(fmt=fmt)), opened(content)
    if fmt == "PNG":
        assert after.tobytes() == before.tobytes()
    else:  # compressed again, but no more than before
        assert after.quantization == before.quantization
        assert max(ImageStat.Stat(ImageChops.difference(before, after)).mean) < 0.1


# --- Damaged pictures ---------------------------------------------------------------


@pytest.mark.parametrize("exif", BROKEN_EXIF.values(), ids=BROKEN_EXIF.keys())
def test_broken_metadata_stops_nothing(client, ready, exif):
    add_cover(client, ready, picture(exif=exif))
    assert info(client, ready) == {"width": 800, "height": 1280, "small": False}
    small = client.get(f"/api/projects/{ready}/cover?size=small")
    assert small.status_code == 200 and opened(small.content).size == (300, 480)
    assert notes(client, ready) == []
    exports_work(client, ready)


def test_a_picture_cut_off_on_the_disk_counts_as_none(client, ready):
    # With noise, so that half of the file holds half of the picture
    out = io.BytesIO()
    Image.effect_noise((800, 1280), 60).save(out, "PNG")
    stored(ready).write_bytes(out.getvalue()[: len(out.getvalue()) // 2])
    assert info(client, ready) is None and cover_of(client, ready) is None
    assert client.get(f"/api/projects/{ready}/cover?size=small").status_code == 404
    assert notes(client, ready) == ["warning"]
    exports_work(client, ready)


# --- Files in use -------------------------------------------------------------------


def test_a_locked_cover_is_an_error_not_a_missing_one(client, ready, monkeypatch):
    add_cover(client, ready, RED)
    lock_reads(monkeypatch, projects.COVER_FILE, float("inf"))
    base = f"/api/projects/{ready}"
    for path in ("cover", "cover?size=small", "cover/info"):
        response = client.get(f"{base}/{path}")
        assert (response.status_code, code(response)) == (409, "covers.in_use"), path
    # The other formats do not need it, and the book does have one
    assert notes(client, ready) == []
    assert client.post(f"{base}/book/export/docx").status_code == 200
    response = client.post(f"{base}/book/export/epub")
    assert (response.status_code, code(response)) == (409, "covers.in_use")


def test_a_file_that_cannot_be_read_is_no_missing_pandoc(client, ready, monkeypatch):
    add_cover(client, ready, RED)

    def broken(path):
        raise OSError(errno.EIO, "I/O error")

    monkeypatch.setattr(jsonfile, "read_bytes", broken)
    response = client.post(f"/api/projects/{ready}/book/export/epub")
    assert (response.status_code, code(response)) == (500, "covers.file_error")


def test_a_short_lock_is_waited_for(client, ready, monkeypatch):
    add_cover(client, ready, RED)
    lock_reads(monkeypatch, projects.COVER_FILE, 2)
    assert embedded(client, ready)[0] == RED


def test_replacing_or_removing_a_locked_cover_says_so(client, project, monkeypatch):
    slug = project["slug"]
    add_cover(client, slug, RED)
    record_pauses(monkeypatch)

    def refuse(real):
        def call(path, *args, **kwargs):
            if projects.COVER_FILE in path.name and not (
                real.__name__ == "unlink" and path.name.endswith(".tmp")
            ):
                raise PermissionError("locked")
            return real(path, *args, **kwargs)

        return call

    for method in ("replace", "unlink"):
        monkeypatch.setattr(Path, method, refuse(getattr(Path, method)))
    for response in (upload(client, slug, BLUE), client.delete(f"/api/projects/{slug}/cover")):
        assert (response.status_code, code(response)) == (409, "covers.in_use")
        assert response.json()["detail"]["params"] == {"title": "Die Nebelküste"}
    assert cover_of(client, slug) == RED
    assert [p.name for p in stored(slug).parent.glob("cover*")] == [projects.COVER_FILE]


def test_a_project_that_goes_meanwhile_does_not_come_back(client, project, monkeypatch):
    slug = project["slug"]
    folder, check = projects.project_dir(slug), covers._check

    def check_and_go(content):
        check(content)
        folder.rename(folder.parent.parent / "weg")

    monkeypatch.setattr(covers, "_check", check_and_go)
    assert upload(client, slug, RED).status_code == 404
    assert not folder.exists()


# --- Small version ------------------------------------------------------------------


def test_sixteen_bit_grey_keeps_its_brightness(client, project):
    out = io.BytesIO()
    Image.new("I;16", (800, 1280), 0x4000).save(out, "PNG")
    add_cover(client, project["slug"], out.getvalue())
    small = client.get(f"/api/projects/{project['slug']}/cover?size=small")
    assert all(abs(value - 0x40) <= 2 for value in opened(small.content).getpixel((100, 100)))


def test_parallel_first_requests_read_the_picture_once(client, project, monkeypatch):
    slug = project["slug"]
    add_cover(client, slug, RED)
    reads, real = [], jsonfile.read_bytes

    def slow(path):
        reads.append(path)
        time.sleep(0.05)
        return real(path)

    monkeypatch.setattr(jsonfile, "read_bytes", slow)
    threads = [threading.Thread(target=covers.small, args=(slug,)) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(reads) == 1
