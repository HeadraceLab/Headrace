"""Notes kept in memory"""


class NoteStore:
    def __init__(self):
        self._notes = []

    def add(self, text: str) -> int:
        self._notes.append(text)
        return len(self._notes)

    def find(self, word: str) -> list[str]:
        return [note for note in self._notes if word in note]
