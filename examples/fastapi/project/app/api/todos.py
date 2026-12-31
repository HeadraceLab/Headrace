from fastapi import APIRouter

from app.crud.todos import add_todo, list_todos
from app.models.todo import Todo

router = APIRouter(prefix="/todos")


@router.get("/")
def read_todos() -> list[Todo]:
    return list_todos()


@router.post("/")
def create_todo(title: str) -> Todo:
    return add_todo(title)
