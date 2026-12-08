"""Genre data files: optional subgenre part files next to the main genre file."""

import pytest

from app.genres import service


def _ids(items):
    return [i.id for i in items]


def test_subgenre_part_files_belong_to_a_known_genre():
    parts = sorted(service.DATA_DIR.glob("*.subgenres.*.yaml"))
    assert parts
    known = set(service.SUBGENRE_FILES.values())
    for part in parts:
        assert part in known, part.name


@pytest.mark.parametrize("language", ["de", "en"])
def test_fantasy_subgenres_span_main_and_part_file(language):
    ids = _ids(service.load("fantasy", language).subgenres)
    assert ids == [
        "epic",
        "sword_sorcery",
        "grimdark",
        "urban",
        "low",
        "mythic",
        "litrpg",
        "progression",
        "cultivation",
        "romantasy",
        "cozy",
        "portal",
        "dark",
    ]


def test_part_file_with_other_keys_is_rejected(tmp_path, monkeypatch):
    main = tmp_path / "fantasy.en.yaml"
    main.write_text(service.GENRE_FILES[("fantasy", "en")].read_text("utf-8"), "utf-8")
    part = tmp_path / "fantasy.subgenres.en.yaml"
    part.write_text("subgenres: []\nguidelines: []\n", "utf-8")
    monkeypatch.setitem(service.GENRE_FILES, ("fantasy", "en"), main)
    monkeypatch.setitem(service.SUBGENRE_FILES, ("fantasy", "en"), part)
    service.load.cache_clear()
    try:
        with pytest.raises(ValueError):
            service.load("fantasy", "en")
    finally:
        service.load.cache_clear()
