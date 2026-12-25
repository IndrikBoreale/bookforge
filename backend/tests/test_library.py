from app.library import store as library
from tests.fixtures import DE_PARAGRAPHS, EN_PARAGRAPHS, long_text, make_epub
from tests.helpers.files import lock_reads


def upload(client, name, content, kind="reference"):
    return client.post("/api/library", files=[("files", (name, content))], data={"kind": kind})


def test_upload_txt_detects_language_metrics_and_indexes(client):
    response = upload(client, "eigen.txt", long_text(DE_PARAGRAPHS).encode(), kind="own")
    assert response.status_code == 201
    item = response.json()[0]
    assert item["kind"] == "own"
    assert item["weight"] == 3.0
    assert item["language"] == "de"
    assert item["word_count"] > 300

    # Background task runs in the TestClient right after the response
    detail = client.get(f"/api/library/{item['id']}").json()
    assert detail["index_status"] == "ready"
    assert detail["metrics"]["dialogue_ratio"] > 0
    assert detail["excerpt"].startswith("Mara Lindqvist stieg")


def test_upload_epub_uses_metadata(client, tmp_path):
    path = make_epub(tmp_path / "b.epub", DE_PARAGRAPHS * 3, "Die Nebelküste", "A. Autorin")
    item = upload(client, "b.epub", path.read_bytes()).json()[0]
    assert item["title"] == "Die Nebelküste"
    assert item["author"] == "A. Autorin"
    assert item["weight"] == 1.0


def test_update_kind_resets_weight_and_language_recomputes(client):
    item = upload(client, "en.txt", long_text(EN_PARAGRAPHS).encode()).json()[0]
    assert item["language"] == "en"
    updated = client.patch(f"/api/library/{item['id']}", json={"kind": "own"}).json()
    assert updated["weight"] == 3.0
    custom = client.patch(f"/api/library/{item['id']}", json={"weight": 5}).json()
    assert custom["weight"] == 5.0


def test_rejects_bad_files_and_cleans_up(client, tmp_path):
    bad = upload(client, "x.docx", b"123")
    assert bad.status_code == 400
    assert bad.json()["detail"]["code"] == "library.invalid_type"
    too_short = upload(client, "kurz.txt", b"Nur drei Worte.")
    assert too_short.status_code == 400
    assert too_short.json()["detail"]["code"] == "library.no_text"
    assert client.get("/api/library").json() == []
    assert not any((tmp_path / "data" / "library").iterdir())


def test_delete(client, tmp_path):
    item = upload(client, "a.txt", long_text(DE_PARAGRAPHS).encode()).json()[0]
    assert client.delete(f"/api/library/{item['id']}").status_code == 204
    assert client.get(f"/api/library/{item['id']}").status_code == 404
    assert not (tmp_path / "data" / "library" / str(item["id"])).exists()


def test_embedding_failure_marks_unavailable(client):
    from app.style import passages

    def broken(texts):
        raise RuntimeError("kein Modell")

    passages.set_embedder(broken)
    item = upload(client, "a.txt", long_text(DE_PARAGRAPHS).encode()).json()[0]
    assert client.get(f"/api/library/{item['id']}").json()["index_status"] == "unavailable"


def test_a_text_that_cannot_be_read_has_no_fingerprint_and_says_so(client, monkeypatch, caplog):
    """Without one another device may not recognise the book."""
    item = library.add_item("eigen.txt", long_text(DE_PARAGRAPHS).encode(), "own").id
    lock_reads(monkeypatch, library.TEXT_FILE, times=float("inf"))
    assert library.fingerprint(item) is None
    [record] = [r for r in caplog.records if r.name == "app.library.store"]
    assert record.levelname == "WARNING" and "locked" in str(record.exc_info[1])
    monkeypatch.undo()
    assert library.fingerprint(item)
