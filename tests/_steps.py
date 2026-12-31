"""Steps of a hand-written scan, counted without a clock (line R-D, ruling C7): a scan given a Scanned string counts
the characters it reads through the string's methods (an index, a slice, find, rfind, startswith, endswith), so that a
test can say how its count grows with the input. A regular expression run on a Scanned string reads it in C and counts
nothing, so a scan that went back to a regex counts zero and fails the tests that ask for a count above zero.
"""


class Scanned(str):
    """A str that counts the characters its methods read (steps)"""

    steps = 0

    def __new__(cls, text):
        return super().__new__(cls, text)

    def _add(self, count):
        Scanned.steps += max(int(count), 1)

    def __getitem__(self, key):
        result = super().__getitem__(key)
        self._add(len(result))
        return result

    def find(self, sub, start=0, end=None):
        end = len(self) if end is None else end
        found = super().find(sub, start, end)
        self._add((found + len(sub) if found >= 0 else end) - (start or 0))
        return found

    def rfind(self, sub, start=0, end=None):
        end = len(self) if end is None else end
        found = super().rfind(sub, start, end)
        self._add(end - (found if found >= 0 else (start or 0)))
        return found

    def startswith(self, prefix, start=0, end=None):
        self._add(len(prefix) if isinstance(prefix, str) else max(map(len, prefix)))
        return super().startswith(prefix, start, len(self) if end is None else end)

    def endswith(self, suffix, start=0, end=None):
        self._add(len(suffix) if isinstance(suffix, str) else max(map(len, suffix)))
        return super().endswith(suffix, start, len(self) if end is None else end)

    def count(self, sub, start=0, end=None):
        end = len(self) if end is None else end
        self._add(end - (start or 0))
        return super().count(sub, start, end)


class Counted(list):
    """A list that counts the items read from it by index (reads): the tokens of a walk, so that a test can say how
    the number of tokens a walk reads grows with the input"""

    reads = 0

    def __getitem__(self, key):
        result = super().__getitem__(key)
        Counted.reads += len(result) if isinstance(key, slice) else 1
        return result


def lines_run(function, module, *args):
    """The Python lines function(*args) runs in the file of module (a trace, no clock): the operations of a scan that
    reads a plain string the test cannot hand it as a Scanned one. The tracer in place before (a coverage tool's) is
    put back after"""
    import sys
    target, count = module.__file__, [0]

    def trace(frame, event, arg):
        if frame.f_code.co_filename != target:
            return None
        if event == "line":
            count[0] += 1
        return trace

    before = sys.gettrace()
    sys.settrace(trace)
    try:
        function(*args)
    finally:
        sys.settrace(before)
    return count[0]


def steps_of(function, text, *args):
    """The characters function(Scanned(text), *args) reads"""
    Scanned.steps = 0
    function(Scanned(text), *args)
    return Scanned.steps


def grows_linearly(function, make, *args, small=500):
    """(steps at small, steps at four times small, whether the larger reads at most six times the smaller and the
    smaller reads something): linear reads four times, quadratic sixteen"""
    a = steps_of(function, make(small), *args)
    b = steps_of(function, make(4 * small), *args)
    return a, b, a > 0 and b <= 6 * a
