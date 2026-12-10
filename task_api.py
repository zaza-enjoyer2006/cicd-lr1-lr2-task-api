from itertools import count
from threading import Lock
from typing import Annotated

from fastapi import FastAPI, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, StringConstraints


class TaskInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, json_schema_extra={"examples": [{"title": "Review CI", "done": False}]})

    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    done: bool = False


class Task(TaskInput):
    id: int


class ErrorDetail(BaseModel):
    detail: str


NOT_FOUND = {404: {"model": ErrorDetail, "description": "Task not found"}}


class TaskStore:
    def __init__(self) -> None:
        self._tasks: dict[int, Task] = {}
        self._ids = count(1)
        self._lock = Lock()

    def list(self) -> list[Task]:
        with self._lock:
            return list(self._tasks.values())

    def create(self, data: TaskInput) -> Task:
        with self._lock:
            task = Task(id=next(self._ids), **data.model_dump())
            self._tasks[task.id] = task
            return task

    def get(self, task_id: int) -> Task:
        with self._lock:
            return self._tasks[task_id]

    def replace(self, task_id: int, data: TaskInput) -> Task:
        with self._lock:
            if task_id not in self._tasks:
                raise KeyError(task_id)
            task = Task(id=task_id, **data.model_dump())
            self._tasks[task_id] = task
            return task

    def delete(self, task_id: int) -> None:
        with self._lock:
            del self._tasks[task_id]


def create_app() -> FastAPI:
    api = FastAPI(title="Task API", version="1.0.0", description="CRUD for a simple task list.")
    store = TaskStore()

    @api.get("/api/tasks", tags=["Tasks"])
    def list_tasks() -> list[Task]:
        return store.list()

    @api.post("/api/tasks", status_code=status.HTTP_201_CREATED, tags=["Tasks"],
              responses={201: {"headers": {"Location": {"schema": {"type": "string"}}}}})
    def create_task(data: TaskInput, response: Response) -> Task:
        task = store.create(data)
        response.headers["Location"] = f"/api/tasks/{task.id}"
        return task

    @api.get("/api/tasks/{task_id}", responses=NOT_FOUND, tags=["Tasks"])
    def get_task(task_id: int) -> Task:
        try:
            return store.get(task_id)
        except KeyError:
            raise HTTPException(404, "Task not found") from None

    @api.put("/api/tasks/{task_id}", responses=NOT_FOUND, tags=["Tasks"])
    def replace_task(task_id: int, data: TaskInput) -> Task:
        try:
            return store.replace(task_id, data)
        except KeyError:
            raise HTTPException(404, "Task not found") from None

    @api.delete("/api/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT,
                responses=NOT_FOUND, tags=["Tasks"])
    def delete_task(task_id: int) -> Response:
        try:
            store.delete(task_id)
        except KeyError:
            raise HTTPException(404, "Task not found") from None
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return api


app = create_app()
