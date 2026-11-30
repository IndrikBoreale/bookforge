def test_upload_list_read_delete_script(client, project):
    slug = project["slug"]
    response = client.post(
        f"/api/projects/{slug}/script",
        files=[
            ("files", ("01 Anfang.md", "# Kapitel 1\r\nMara erreicht die Küste.".encode())),
            ("files", ("notizen.txt", "﻿Lose Ideen".encode())),
        ],
    )
    assert response.status_code == 201
    assert {f["name"] for f in response.json()} == {"01 Anfang.md", "notizen.txt"}

    content = client.get(f"/api/projects/{slug}/script/01 Anfang.md").json()["content"]
    assert content == "# Kapitel 1\nMara erreicht die Küste."
    assert client.get(f"/api/projects/{slug}/script/notizen.txt").json()["content"] == (
        "Lose Ideen"
    )

    assert client.delete(f"/api/projects/{slug}/script/notizen.txt").status_code == 204
    assert [f["name"] for f in client.get(f"/api/projects/{slug}/script").json()] == [
        "01 Anfang.md"
    ]


def test_rejects_wrong_type_and_traversal(client, project):
    slug = project["slug"]
    bad = client.post(f"/api/projects/{slug}/script", files=[("files", ("buch.pdf", b"%PDF"))])
    assert bad.status_code == 400
    assert bad.json()["detail"]["code"] == "script.invalid_type"

    sneaky = client.post(f"/api/projects/{slug}/script", files=[("files", ("../../evil.md", b"x"))])
    assert sneaky.status_code == 201
    assert sneaky.json()[0]["name"] == "evil.md"
