from pydantic import BaseModel

from app.api.todos import read_todos


class Report(BaseModel):
    open_items: int

    @classmethod
    def now(cls) -> "Report":
        return cls(open_items=sum(not todo.done for todo in read_todos()))
