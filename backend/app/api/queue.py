from fastapi import APIRouter

from app.jobs import service as jobs
from app.jobs.models import JobList
from app.jobs.queue import service
from app.jobs.queue.models import QueueOrder

router = APIRouter(prefix="/api/queue", tags=["jobs"])


@router.put("/order")
def reorder(data: QueueOrder) -> JobList:
    """M35: the order in which the waiting tasks run."""
    service.reorder(data.ids)
    return jobs.list_jobs()


@router.post("/resume")
def resume() -> JobList:
    """Goes on after a restart or an error that held the queue."""
    service.resume()
    return jobs.list_jobs()


@router.delete("/{item_id}")
def remove(item_id: int) -> JobList:
    """Takes a waiting task out of the queue, or one that ended off the list."""
    service.remove(item_id)
    return jobs.list_jobs()
