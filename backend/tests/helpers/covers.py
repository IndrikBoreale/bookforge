"""Generated cover pictures and the calls of the cover tests (M33)."""

import io

from PIL import Image


def picture(
    width: int = 800,
    height: int = 1280,
    colour: object = (150, 40, 40),
    fmt="PNG",
    mode="RGB",
    **kw,
) -> bytes:
    """A picture whose upper half has `colour`, so a crop or a turn would show."""
    image = Image.new(mode, (width, height), "white" if mode == "RGB" else 0)
    image.paste(colour, (0, 0, width, height // 2))
    out = io.BytesIO()
    image.save(out, fmt, **kw)
    return out.getvalue()


def opened(content: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(content))
    image.load()
    return image


def upload(client, slug: str, content: bytes, name: str = "cover.png"):
    return client.post(f"/api/projects/{slug}/cover", files={"file": (name, content)})


def add_cover(client, slug: str, content: bytes) -> str:
    """Uploads the picture; returns the value that names it."""
    response = upload(client, slug, content)
    assert response.status_code == 200, response.text
    return response.json()["cover"]


def cover_of(client, slug: str) -> bytes | None:
    response = client.get(f"/api/projects/{slug}/cover")
    if response.status_code == 404:
        return None
    assert response.status_code == 200, response.text
    return response.content
