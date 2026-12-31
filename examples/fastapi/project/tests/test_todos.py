from app.crud.todos import add_todo, list_todos


def test_an_added_todo_is_listed():
    todo = add_todo("write the example")
    assert todo in list_todos()
