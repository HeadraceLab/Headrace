from notes.store import NoteStore


def test_find_returns_the_notes_with_the_word():
    store = NoteStore()
    store.add("buy milk")
    store.add("call home")
    assert store.find("milk") == ["buy milk"]
