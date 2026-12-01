"""Project backup and restore (M14): round trip, checks, automatic backups."""

import io
import json
import zipfile

import pytest

from app.backup import archive, auto
from app.backup.models import FORMAT_VERSION
from app.config import get_settings
from app.library import store as library
from app.projects import store as projects
from tests.fixtures import DE_PARAGRAPHS, long_text
from tests.test_chapters import FakeClaude, draft


@pytest.fixture
def claude():
    from app.llm import client as llm

    fake = FakeClaude()
    llm.set_llm(fake)
    llm.set_stream_llm(fake.stream)
    return fake


@pytest.fixture
def book(client, project, claude):
    """Project with script, Bible entry, style source and one approved chapter."""
    slug = project["slug"]
    client.post(
        f"/api/projects/{slug}/script",
        files=[("files", ("plot.md", "# Plot\nMara hütet den Leuchtturm.".encode()))],
    )
    # The script must be analysed before it may be used for writing
    assert client.post(f"/api/projects/{slug}/script-review/analyze").status_code == 200
    client.post(
        f"/api/projects/{slug}/bible",
        json={"type": "character", "name": "Mara Lindqvist", "aliases": ["Mara"]},
    )
    own = library.add_item("eigen.txt", long_text(DE_PARAGRAPHS).encode(), "own")
    profile = {"sources": [{"item_id": own.id, "weight": 2.0}], "guideline": "Knapp."}
    client.patch(f"/api/projects/{slug}", json={"style_profile": profile})
    client.post(f"/api/projects/{slug}/chapters", json={"title": "Das Licht"})
    draft(client, slug, 1)
    client.put(f"/api/projects/{slug}/chapters/1/content", json={"content": "Bearbeitet."})
    client.post(f"/api/projects/{slug}/chapters/1/approve")
    return slug


def _export(client, slug) -> bytes:
    response = client.post(f"/api/projects/{slug}/backup/export")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    return response.content


def _upload(client, path, data: bytes, **form):
    return client.post(
        path,
        files={"file": ("backup.bookforge.zip", data, "application/zip")},
        data={k: str(v).lower() if isinstance(v, bool) else v for k, v in form.items()},
    )


def _state(client, slug) -> dict:
    project = client.get(f"/api/projects/{slug}").json()
    chapter = client.get(f"/api/projects/{slug}/chapters/1").json()
    return {
        "title": project["title"],
        "genre": project["genre"],
        "guideline": project["style_profile"]["guideline"],
        "bible": sorted(e["name"] for e in client.get(f"/api/projects/{slug}/bible").json()),
        "script": [f["name"] for f in client.get(f"/api/projects/{slug}/script").json()],
        "status": chapter["status"],
        "summary": chapter["summary"],
        "content": chapter["content"],
        "versions": [(v["version"], v["kind"]) for v in chapter["versions"]],
    }


def test_manifest_describes_project(client, book):
    data = _export(client, book)
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        manifest = json.loads(zf.read("manifest.json"))
        names = set(zf.namelist())
    assert manifest["format"] == "bookforge-project"
    assert manifest["format_version"] == FORMAT_VERSION
    assert manifest["project"]["slug"] == book
    assert manifest["stats"]["chapters"] == 1
    assert manifest["stats"]["approved"] == 1
    assert manifest["stats"]["versions"] == 2
    assert manifest["tables"]["entities"] >= 1
    assert manifest["style_sources"][0]["title"] == "eigen"
    assert {"project/project.yaml", "project/project.db", "project/script/plot.md"} <= names
    assert all(n == "manifest.json" or n.startswith("project/") for n in names)


def test_round_trip_on_another_device(client, book, tmp_path, monkeypatch):
    before = _state(client, book)
    data = _export(client, book)

    # Second device: empty data folder, but the same own text in the library
    monkeypatch.setenv("BOOKFORGE_DATA", str(tmp_path / "other"))
    get_settings.cache_clear()
    own = library.add_item("eigen.txt", long_text(DE_PARAGRAPHS).encode(), "own")

    info = _upload(client, "/api/backup/inspect", data).json()
    assert info["exists"] is False
    assert info["suggested_slug"] == book
    assert info["manifest"]["stats"]["approved"] == 1

    response = _upload(client, "/api/backup/import", data)
    assert response.status_code == 201
    result = response.json()
    assert result["replaced"] is False
    assert result["warnings"] == []
    assert _state(client, book) == before
    # Style source remapped to the library ID on this device (via fingerprint)
    sources = result["project"]["style_profile"]["sources"]
    assert sources == [{"item_id": own.id, "weight": 2.0}]
    # Chapter can be reopened and edited normally after the import
    assert client.post(f"/api/projects/{book}/chapters/1/reopen").status_code == 200


def test_import_as_copy_and_replace(client, book):
    data = _export(client, book)
    before = _state(client, book)

    taken = _upload(client, "/api/backup/import", data)
    assert taken.status_code == 409
    assert taken.json()["detail"]["code"] == "backup.slug_taken"
    suggestion = taken.json()["detail"]["params"]["suggestion"]
    assert suggestion == f"{book}-2"

    copy = _upload(client, "/api/backup/import", data, slug=suggestion).json()
    assert copy["project"]["slug"] == suggestion
    assert _state(client, suggestion) == before
    assert {p["slug"] for p in client.get("/api/projects").json()} == {book, suggestion}

    # Change the original, then replace it with the archive
    client.patch(f"/api/projects/{book}", json={"title": "Geändert"})
    client.post(f"/api/projects/{book}/chapters/1/reopen")
    replaced = _upload(client, "/api/backup/import", data, slug=book, replace=True).json()
    assert replaced["replaced"] is True
    assert replaced["safety_backup"]
    assert _state(client, book) == before
    # The safety backup contains the changed state
    names = [b["name"] for b in client.get(f"/api/projects/{book}/backups").json()]
    assert replaced["safety_backup"] in names


def test_missing_sources_and_translation_source_are_reported(client, book, tmp_path, monkeypatch):
    projects.set_translation_of(book, "das-original")
    data = _export(client, book)
    monkeypatch.setenv("BOOKFORGE_DATA", str(tmp_path / "other"))
    get_settings.cache_clear()
    result = _upload(client, "/api/backup/import", data).json()
    codes = {w["code"]: w["params"] for w in result["warnings"]}
    assert codes["backup.missing_sources"] == {"titles": "eigen"}
    assert codes["backup.translation_source_missing"] == {"slug": "das-original"}
    assert result["project"]["style_profile"]["sources"] == []


def _rewrite(data: bytes, change) -> bytes:
    """Copy an archive, letting `change(name, content)` alter or drop entries."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(out, "w") as dst:
        for name in src.namelist():
            result = change(name, src.read(name))
            if result is not None:
                dst.writestr(result[0], result[1])
    return out.getvalue()


def test_invalid_archives_are_rejected(client, book):
    data = _export(client, book)

    def code(payload: bytes) -> str:
        response = _upload(client, "/api/backup/import", payload, slug="neu")
        assert response.status_code == 400
        return response.json()["detail"]["code"]

    assert code(b"no zip") == "backup.invalid_archive"
    assert code(_rewrite(data, lambda n, c: None if n == "manifest.json" else (n, c))) == (
        "backup.invalid_archive"
    )

    def newer(name, content):
        if name == "manifest.json":
            manifest = json.loads(content)
            manifest["format_version"] = FORMAT_VERSION + 1
            return name, json.dumps(manifest)
        return name, content

    response = _upload(client, "/api/backup/import", _rewrite(data, newer), slug="neu")
    assert response.json()["detail"]["code"] == "backup.too_new"
    assert response.json()["detail"]["params"]["supported"] == FORMAT_VERSION

    tampered = _rewrite(
        data,
        lambda n, c: (
            (n, c.replace(b"Leuchtturm", b"Leuchtfeuer")) if n.endswith("plot.md") else (n, c)
        ),
    )
    assert code(tampered) == "backup.corrupt"
    escape = _rewrite(
        data, lambda n, c: ("project/../../evil.md", c) if n.endswith("plot.md") else (n, c)
    )
    assert code(escape) == "backup.corrupt"
    assert not (get_settings().bookforge_data / "evil.md").exists()
    # Nothing half-imported is left behind
    assert not (projects.projects_root() / "neu").exists()
    assert list((get_settings().bookforge_data / ".restore").iterdir()) == []


def test_auto_backup_on_approval_with_retention(client, book, claude, tmp_path):
    target = tmp_path / "cloud"
    saved = client.put(
        "/api/backup/settings", json={"enabled": True, "folder": str(target), "keep": 2}
    ).json()
    assert saved["resolved_folder"] == str(target)

    for number in (2, 3, 4):
        client.post(f"/api/projects/{book}/chapters", json={"title": f"Kapitel {number}"})
        draft(client, book, number)
        client.post(f"/api/projects/{book}/chapters/{number}/approve")

    backups = client.get(f"/api/projects/{book}/backups").json()
    assert len(backups) == 2
    assert [b["approved"] for b in backups] == [4, 3]
    assert all(b["reason"] == "auto" for b in backups)
    assert len(list((target / book).glob("*.bookforge.zip"))) == 2
    assert not list((target / book).glob("*.part"))

    # Restore the older backup over the project
    older = backups[1]["name"]
    restored = client.post(
        f"/api/projects/{book}/backups/{older}/restore", json={"mode": "replace"}
    ).json()
    assert restored["replaced"] is True
    chapters = client.get(f"/api/projects/{book}/chapters").json()
    assert [c["status"] for c in chapters] == ["approved", "approved", "approved"]

    copy = client.post(
        f"/api/projects/{book}/backups/{older}/restore", json={"mode": "copy"}
    ).json()
    assert copy["project"]["slug"] == f"{book}-2"


def test_auto_backup_can_be_disabled(client, book, tmp_path):
    # Enabled by default: approving chapter 1 in the fixture created one backup
    assert len(client.get(f"/api/projects/{book}/backups").json()) == 1
    client.put("/api/backup/settings", json={"enabled": False, "folder": "", "keep": 5})
    auto.auto_backup_safely(book)
    assert len(client.get(f"/api/projects/{book}/backups").json()) == 1


def test_settings_validation_and_backup_names(client, book):
    bad = client.put("/api/backup/settings", json={"folder": "relative/folder", "keep": 3})
    assert bad.json()["detail"]["code"] == "backup.folder_invalid"
    assert client.put("/api/backup/settings", json={"keep": 0}).status_code == 422
    defaults = client.get("/api/backup/settings").json()
    assert defaults["resolved_folder"].endswith("backups")

    created = client.post(f"/api/projects/{book}/backups")
    assert created.status_code == 201
    assert created.json()["reason"] == "manual"
    missing = client.post(
        f"/api/projects/{book}/backups/..%2Fevil.zip/restore", json={"mode": "copy"}
    )
    assert missing.status_code == 404
    assert archive.free_slug(book) == f"{book}-2"


@pytest.fixture
def saga(client, project):
    """Series 'Küstensaga' with two volumes and Mara in the series Bible."""
    from app.llm import client as llm

    first = project["slug"]
    client.patch(f"/api/projects/{first}", json={"naming_rules": ["Nordische Namen"]})
    client.post(
        f"/api/projects/{first}/bible",
        json={"type": "character", "name": "Mara Lindqvist", "aliases": ["Mara"]},
    )
    series = client.post("/api/series", json={"title": "Küstensaga", "from_project": first})
    s = series.json()["slug"]
    client.post(f"/api/series/{s}/volumes/{first}/promote")
    client.put(f"/api/series/{s}/volumes/{first}/summary", json={"summary": "Band 1."})
    llm.set_llm(lambda **kw: "Rückblick.")
    second = client.post(f"/api/series/{s}/volumes/next", json={"title": "Das Nebelmeer"})
    return s, first, second.json()["slug"]


def test_series_volume_round_trip(client, saga, tmp_path, monkeypatch):
    s, first, second = saga
    vol1, vol2 = _export(client, first), _export(client, second)
    with zipfile.ZipFile(io.BytesIO(vol2)) as zf:
        manifest = json.loads(zf.read("manifest.json"))
        assert {"series/series.yaml", "series/series.db"} <= set(zf.namelist())
    assert manifest["series"]["volume"] == 2
    assert manifest["series"]["volumes"] == [first, second]

    # Restoring over the original keeps the (shared, untouched) series
    _upload(client, "/api/backup/import", vol2, slug=second, replace=True)
    assert client.get(f"/api/series/{s}").json()["volumes"] == [first, second]

    # Second device: volume 2 first creates the series, volume 1 keeps its place
    monkeypatch.setenv("BOOKFORGE_DATA", str(tmp_path / "other"))
    get_settings.cache_clear()
    result = _upload(client, "/api/backup/import", vol2).json()
    assert result["warnings"] == [
        {
            "code": "backup.series_volumes_missing",
            "params": {"series": "Küstensaga", "volumes": first},
        }
    ]
    assert result["project"]["series"] == s and result["project"]["volume"] == 2
    assert result["project"]["naming_rules"] == ["Nordische Namen"]
    assert [e["name"] for e in client.get(f"/api/series/{s}/bible").json()] == ["Mara Lindqvist"]
    assert [v["slug"] for v in client.get(f"/api/series/{s}").json()["volume_info"]] == [second]

    result = _upload(client, "/api/backup/import", vol1).json()
    assert result["warnings"] == []
    assert result["project"]["volume"] == 1
    detail = client.get(f"/api/series/{s}").json()
    assert detail["volumes"] == [first, second]
    assert detail["volume_info"][0]["summary"] == "Band 1."

    # Under another slug the volume becomes a standalone book with the series settings
    copy = _upload(client, "/api/backup/import", vol2, slug="nebelmeer-kopie").json()
    assert copy["warnings"] == [
        {"code": "backup.series_not_joined", "params": {"series": "Küstensaga"}}
    ]
    assert copy["project"]["series"] is None
    assert copy["project"]["naming_rules"] == ["Nordische Namen"]
    assert client.get(f"/api/series/{s}").json()["volumes"] == [first, second]
