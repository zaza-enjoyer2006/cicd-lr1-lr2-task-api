from typing import Annotated

from fastapi import FastAPI, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from database import TaskRecord, database_engine
from migrate import schema_is_current


class TaskInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    done: bool = False


class Task(TaskInput):
    model_config = ConfigDict(from_attributes=True)

    id: int


class ErrorDetail(BaseModel):
    detail: str


NOT_FOUND = {404: {"model": ErrorDetail, "description": "Task not found"}}


class TaskStore:
    def __init__(self, engine) -> None:
        self.engine = engine

    def list(self) -> list[Task]:
        with Session(self.engine) as session:
            rows = session.scalars(select(TaskRecord).order_by(TaskRecord.id))
            return [Task.model_validate(row) for row in rows]

    def create(self, data: TaskInput) -> Task:
        with Session(self.engine) as session, session.begin():
            row = TaskRecord(**data.model_dump())
            session.add(row)
            session.flush()
            return Task.model_validate(row)

    def get(self, task_id: int) -> Task:
        with Session(self.engine) as session:
            row = session.get(TaskRecord, task_id)
            if row is None:
                raise KeyError(task_id)
            return Task.model_validate(row)

    def replace(self, task_id: int, data: TaskInput) -> Task:
        with Session(self.engine) as session, session.begin():
            row = session.get(TaskRecord, task_id, with_for_update=True)
            if row is None:
                raise KeyError(task_id)
            row.title = data.title
            row.done = data.done
            return Task.model_validate(row)

    def delete(self, task_id: int) -> None:
        with Session(self.engine) as session, session.begin():
            row = session.get(TaskRecord, task_id, with_for_update=True)
            if row is None:
                raise KeyError(task_id)
            session.delete(row)


def create_app(engine=None) -> FastAPI:
    api = FastAPI(title="Task API", version="1.1.0", description="CRUD for a simple task list.")
    store = TaskStore(engine if engine is not None else database_engine())

    @api.get("/api/health", include_in_schema=False)
    def ready() -> dict[str, str]:
        try:
            with store.engine.connect() as connection:
                if schema_is_current(connection):
                    return {"status": "ready"}
        except SQLAlchemyError:
            pass
        raise HTTPException(503, "Database schema unavailable")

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
