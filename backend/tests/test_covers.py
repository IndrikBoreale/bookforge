"""Covers (M33): upload, small version, backup, plot variants, translations and EPUB."""

import io
import re
import zipfile

import pytest
import yaml
from PIL import Image

from app.projects import covers
from app.projects import store as projects
from tests.helpers.backup import _export, _upload
from tests.helpers.book import make_book
from tests.helpers.covers import add_cover, cover_of, opened, picture, upload
from tests.helpers.series import write_book
from tests.helpers.variants import adopt, branch

RED = picture(colour=(150, 40, 40))
BLUE = picture(colour=(30, 60, 160), fmt="JPEG")


def code(response) -> str:
    return response.json()["detail"]["code"]


def info(client, slug: str) -> dict | None:
    return client.get(f"/api/projects/{slug}/cover/info").json()


def without_cover(client, slug: str) -> bool:
    return (
        cover_of(client, slug) is None
        and info(client, slug) is None
        and client.get(f"/api/projects/{slug}").json()["cover"] is None
    )


# --- Upload -------------------------------------------------------------------------


def test_upload_shows_in_the_project_and_the_list(client, project):
    slug = project["slug"]
    assert project["cover"] is None and without_cover(client, slug)
    version = add_cover(client, slug, RED)
    assert version
    assert client.get(f"/api/projects/{slug}").json()["cover"] == version
    assert [p["cover"] for p in client.get("/api/projects").json()] == [version]
    assert cover_of(client, slug) == RED


def test_the_version_is_never_written_to_the_project_file(client, project):
    slug = project["slug"]
    add_cover(client, slug, RED)
    client.patch(f"/api/projects/{slug}", json={"title": "Neu", "cover": "x"})
    stored = yaml.safe_load((projects.project_dir(slug) / "project.yaml").read_text("utf-8"))
    assert stored["title"] == "Neu" and "cover" not in stored


def test_a_new_picture_replaces_the_old_one(client, project):
    slug = project["slug"]
    first = add_cover(client, slug, RED)
    assert opened(client.get(f"/api/projects/{slug}/cover?size=small").content)
    assert add_cover(client, slug, BLUE) != first
    response = client.get(f"/api/projects/{slug}/cover")
    assert response.content == BLUE and response.headers["content-type"] == "image/jpeg"
    small = opened(client.get(f"/api/projects/{slug}/cover?size=small").content)
    assert small.getpixel((10, 10))[2] > 120  # blue, not the red one made before
    folder = projects.project_dir(slug)
    assert [p.name for p in folder.iterdir() if "cover" in p.name] == [projects.COVER_FILE]


def test_removing_leaves_the_book_without_a_cover(client, project):
    slug = project["slug"]
    add_cover(client, slug, RED)
    assert client.delete(f"/api/projects/{slug}/cover").json()["cover"] is None
    assert without_cover(client, slug)
    assert code(client.delete(f"/api/projects/{slug}/cover")) == "covers.not_found"


@pytest.mark.parametrize(
    ("content", "error"),
    [
        (b"%PDF-1.7 not a picture", "covers.invalid_type"),
        (b"", "covers.invalid_type"),
        (picture(fmt="GIF"), "covers.invalid_type"),
        (b'<svg xmlns="http://www.w3.org/2000/svg"/>', "covers.invalid_type"),
        (RED[: len(RED) // 2], "covers.damaged"),
        (BLUE[: len(BLUE) // 2], "covers.damaged"),
        (picture(covers.MAX_SIDE + 1, 10), "covers.too_many_pixels"),
    ],
)
def test_the_content_decides_what_is_refused(client, project, content, error):
    slug = project["slug"]
    add_cover(client, slug, RED)
    response = upload(client, slug, content, "cover.jpg")
    assert (response.status_code, code(response)) == (400, error)
    assert cover_of(client, slug) == RED  # the old one stays


def test_the_file_name_does_not_matter(client, project):
    slug = project["slug"]
    assert upload(client, slug, BLUE, "notes.txt").status_code == 200
    assert client.get(f"/api/projects/{slug}/cover").headers["content-type"] == "image/jpeg"


def test_too_large_a_file_is_refused(client, project, monkeypatch):
    monkeypatch.setattr(covers, "MAX_BYTES", len(RED))
    assert upload(client, project["slug"], RED).status_code == 200
    assert code(upload(client, project["slug"], RED + b"x")) == "covers.too_large"


def test_a_small_picture_is_accepted_and_named_as_small(client, project):
    slug = project["slug"]
    add_cover(client, slug, picture(600, 999))
    assert info(client, slug) == {"width": 600, "height": 999, "small": True}
    add_cover(client, slug, picture(625, 1000))
    assert info(client, slug)["small"] is False


def test_unknown_project(client):
    assert upload(client, "gibt-es-nicht", RED).status_code == 404


# --- What the pages load ------------------------------------------------------------


def test_the_small_version_shows_the_whole_picture(client, project):
    slug = project["slug"]
    add_cover(client, slug, picture(1600, 2560))
    response = client.get(f"/api/projects/{slug}/cover?size=small")
    image = opened(response.content)
    assert response.headers["content-type"] == "image/jpeg" and image.size == (300, 480)
    assert image.getpixel((5, 5))[0] < 180 and min(image.getpixel((295, 475))) > 240


def test_the_small_version_handles_any_kind_of_picture(client, project):
    slug = project["slug"]

    def small(content: bytes) -> Image.Image:
        add_cover(client, slug, content)
        return opened(client.get(f"/api/projects/{slug}/cover?size=small").content)

    assert small(picture(200, 320)).size == (200, 320)  # never enlarged
    see_through = small(picture(mode="RGBA", colour=(150, 40, 40, 255)))
    assert min(see_through.getpixel((150, 470))) > 240  # white, not black
    assert small(picture(mode="CMYK", colour=(0, 200, 200, 0), fmt="JPEG")).mode == "RGB"
    exif = Image.Exif()
    exif[0x0112] = 6  # stored lying on its side
    turned = picture(1280, 800, fmt="JPEG", exif=exif)
    assert small(turned).size == (300, 480)
    assert info(client, slug) == {"width": 800, "height": 1280, "small": False}


def test_the_browser_keeps_only_the_named_picture(client, project):
    slug = project["slug"]
    old = add_cover(client, slug, RED)
    new = add_cover(client, slug, BLUE)

    def cache(query: str) -> str:
        return client.get(f"/api/projects/{slug}/cover?{query}").headers["cache-control"]

    assert "immutable" in cache(f"v={new}") and "immutable" in cache(f"size=small&v={new}")
    assert cache(f"v={old}") == cache("") == "no-cache"


def test_a_foreign_file_in_the_folder_is_not_served(client, project):
    slug = project["slug"]
    (projects.project_dir(slug) / projects.COVER_FILE).write_bytes(b"<script>alert(1)</script>")
    assert cover_of(client, slug) is None and info(client, slug) is None
    assert client.get(f"/api/projects/{slug}/cover?size=small").status_code == 404


# --- Backup, variants, translations -------------------------------------------------


def test_backup_round_trip_keeps_the_picture(client, project):
    slug = project["slug"]
    add_cover(client, slug, RED)
    archive = _export(client, slug)
    copy = _upload(client, "/api/backup/import", archive, slug="kopie")
    assert copy.status_code == 201, copy.text
    assert cover_of(client, "kopie") == RED
    add_cover(client, slug, BLUE)
    replaced = _upload(client, "/api/backup/import", archive, replace=True)
    assert replaced.status_code == 201, replaced.text
    assert cover_of(client, slug) == RED


def test_restoring_a_backup_without_a_cover_leaves_none(client, project):
    slug = project["slug"]
    archive = _export(client, slug)
    add_cover(client, slug, RED)
    assert _upload(client, "/api/backup/import", archive, replace=True).status_code == 201
    assert without_cover(client, slug)


def test_a_variant_gets_a_copy_and_adopting_keeps_the_originals(client, project):
    slug = project["slug"]
    write_book(slug, ["Text 1.", "Text 2."])
    add_cover(client, slug, RED)
    variant = branch(client, slug, 2)
    assert cover_of(client, variant) == RED
    add_cover(client, variant, BLUE)
    assert cover_of(client, slug) == RED
    adopt(client, variant)
    assert cover_of(client, slug) == RED
    stored = yaml.safe_load((projects.project_dir(slug) / "project.yaml").read_text("utf-8"))
    assert "cover" not in stored


def test_a_variant_of_a_book_without_a_cover_has_none(client, project):
    write_book(project["slug"], ["Text 1."])
    assert without_cover(client, branch(client, project["slug"], 1))


def test_a_translation_has_a_cover_of_its_own(client, project):
    slug = project["slug"]
    add_cover(client, slug, RED)
    translation = client.post(f"/api/projects/{slug}/translations").json()["slug"]
    assert without_cover(client, translation)
    add_cover(client, translation, BLUE)
    assert cover_of(client, slug) == RED and cover_of(client, translation) == BLUE


# --- Export -------------------------------------------------------------------------


@pytest.fixture
def ready(client, project) -> str:
    slug = project["slug"]
    client.patch(f"/api/projects/{slug}", json={"book": {"author": "Ada"}})
    make_book(client, slug, [("Das Licht", "Der Wind war kalt.")])
    return slug


def epub(client, slug: str) -> zipfile.ZipFile:
    response = client.post(f"/api/projects/{slug}/book/export/epub")
    assert response.status_code == 200, response.text
    return zipfile.ZipFile(io.BytesIO(response.content))


@pytest.mark.parametrize(("content", "media"), [(RED, "image/png"), (BLUE, "image/jpeg")])
def test_the_epub_has_the_cover_as_image_and_first_page(client, ready, content, media):
    add_cover(client, ready, content)
    book = epub(client, ready)
    names = book.namelist()
    opf_name = next(n for n in names if n.endswith(".opf"))
    opf = book.read(opf_name).decode()
    item = re.search(r'<item[^>]*properties="cover-image"[^>]*>', opf)[0]
    assert f'media-type="{media}"' in item
    href = re.search(r'href="([^"]+)"', item)[1]
    assert book.read(opf_name.rpartition("/")[0] + "/" + href) == content
    first = re.search(r'<itemref idref="([^"]+)"', opf)[1]
    page = re.search(rf'<item[^>]*id="{first}"[^>]*href="([^"]+)"', opf)[1]
    assert href.rpartition("/")[2] in book.read(opf_name.rpartition("/")[0] + "/" + page).decode()


def test_without_a_cover_the_export_works_and_the_preflight_says_so(client, ready):
    def notes() -> list[str]:
        result = client.get(f"/api/projects/{ready}/book/preflight").json()
        assert result["ok"] is True
        return [i["severity"] for i in result["items"] if i["code"] == "export.no_cover"]

    assert notes() == ["warning"]
    assert "cover-image" not in " ".join(
        epub(client, ready).read(n).decode() for n in epub(client, ready).namelist() if ".opf" in n
    )
    add_cover(client, ready, RED)
    assert notes() == []
