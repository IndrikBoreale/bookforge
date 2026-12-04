"""Reordering the outline moves thread and setup chapter numbers along (issue #133)."""


def _put(client, slug, entries):
    res = client.put(f"/api/projects/{slug}/outline", json={"entries": entries})
    assert res.status_code == 200, res.text
    return res.json()


def test_reorder_and_delete_keep_threads_and_setups_on_their_content(client, project):
    slug = project["slug"]
    _put(client, slug, [{"title": t} for t in "ABCD"])  # A=1 B=2 C=3 D=4
    thread = client.post(
        f"/api/projects/{slug}/threads",
        json={
            "title": "Signal",
            "planned_open_chapter": 2,  # B
            "planned_resolve_chapter": 4,  # D
            "events": [
                {"chapter": 2, "kind": "opened"},  # B
                {"chapter": 3, "kind": "developed"},  # C (deleted)
                {"chapter": 7, "kind": "developed"},  # outside the outline
            ],
        },
    ).json()
    setup = client.post(
        f"/api/projects/{slug}/setups",
        json={
            "description": "Key",
            "planted_chapter": 1,  # A
            "payoff_chapter": 4,  # D
            "resolved_chapter": 3,  # C (deleted)
        },
    ).json()
    swapped = client.post(
        f"/api/projects/{slug}/setups",
        json={"description": "Letter", "planted_chapter": 1, "payoff_chapter": 2},  # A -> B
    ).json()

    # New order: D, new entry, B, A; C is deleted.
    saved = _put(
        client,
        slug,
        [
            {"title": "D", "source": 4},
            {"title": "New", "source": None},
            {"title": "B", "source": 2},
            {"title": "A", "source": 1},
        ],
    )
    assert [e["title"] for e in saved["entries"]] == ["D", "New", "B", "A"]

    t = client.get(f"/api/projects/{slug}/threads").json()[0]
    assert t["id"] == thread["id"]
    assert [(e["chapter"], e["kind"]) for e in t["events"]] == [(3, "opened"), (7, "developed")]
    # B=3 opens, D=1 would resolve before it: the resolve becomes flexible.
    assert (t["planned_open_chapter"], t["planned_resolve_chapter"]) == (3, None)

    setups = {s["id"]: s for s in client.get(f"/api/projects/{slug}/setups").json()}
    key = setups[setup["id"]]
    # A=4, D=1 would pay off before the plant: the payoff becomes flexible; C is gone.
    assert (key["planted_chapter"], key["payoff_chapter"], key["resolved_chapter"]) == (
        4,
        None,
        None,
    )
    letter = setups[swapped["id"]]
    assert (letter["planted_chapter"], letter["payoff_chapter"]) == (4, None)

    # Stored data stays editable (invariants hold after the remap).
    res = client.patch(f"/api/projects/{slug}/threads/{thread['id']}", json={"description": "x"})
    assert res.status_code == 200


def test_plain_reorder_and_saves_without_sources_do_not_remap(client, project):
    slug = project["slug"]
    _put(client, slug, [{"title": t} for t in "ABC"])
    setup = client.post(
        f"/api/projects/{slug}/setups",
        json={"description": "Key", "planted_chapter": 1, "payoff_chapter": 3},
    ).json()

    # Without sources (old clients, generate_outline) numbers stay as they are.
    _put(client, slug, [{"title": "C"}, {"title": "B"}, {"title": "A"}])
    got = client.get(f"/api/projects/{slug}/setups").json()[0]
    assert (got["planted_chapter"], got["payoff_chapter"]) == (1, 3)

    # Order is now C, B, A; swapping B and A with sources: chapter 1 stays, 3 moves to 2.
    _put(
        client,
        slug,
        [{"title": "C", "source": 1}, {"title": "A", "source": 3}, {"title": "B", "source": 2}],
    )
    got = client.get(f"/api/projects/{slug}/setups").json()[0]
    assert got["id"] == setup["id"]
    assert (got["planted_chapter"], got["payoff_chapter"]) == (1, 2)
