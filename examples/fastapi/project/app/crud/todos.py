from app.core.config import PAGE_SIZE
from app.models.todo import Todo

_TODOS: dict[int, Todo] = {}


def add_todo(title: str) -> Todo:
    todo = Todo(id=len(_TODOS) + 1, title=title)
    _TODOS[todo.id] = todo
    return todo


def list_todos() -> list[Todo]:
    return list(_TODOS.values())[:PAGE_SIZE]
