from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Form, Response, UploadFile

from app.library import store
from app.library.models import LibraryItem, LibraryItemDetail, LibraryItemUpdate
from app.style.passages import index_item

router = APIRouter(prefix="/api/library", tags=["library"])


@router.get("")
def list_items() -> list[LibraryItem]:
    return store.list_items()


@router.post("", status_code=201)
async def upload(
    background: BackgroundTasks,
    files: list[UploadFile],
    kind: Literal["own", "reference"] = Form("reference"),
) -> list[LibraryItem]:
    added = []
    for file in files:
        item = store.add_item(file.filename or "", await file.read(), kind)
        background.add_task(index_item, item.id)
        added.append(item)
    return added


@router.get("/{item_id}")
def get_item(item_id: int) -> LibraryItemDetail:
    return store.get_detail(item_id)


@router.patch("/{item_id}")
def update_item(item_id: int, data: LibraryItemUpdate) -> LibraryItem:
    return store.update_item(item_id, data)


@router.post("/{item_id}/reindex", status_code=202)
def reindex(item_id: int, background: BackgroundTasks) -> LibraryItem:
    store.set_index_status(item_id, "pending")
    background.add_task(index_item, item_id)
    return store.get_item(item_id)


@router.delete("/{item_id}", status_code=204)
def delete_item(item_id: int) -> Response:
    store.delete_item(item_id)
    return Response(status_code=204)
