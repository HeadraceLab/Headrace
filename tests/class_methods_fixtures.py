"""Fixtures of the methods-per-class check of the seven languages beyond Python (stream class-methods-check): for each
language a file that declares a type of N counted members, in the language's own form, and the family it belongs to"""


def _members(form: str, count: int, start: int = 0) -> str:
    return "\n".join(form.format(i=i) for i in range(start, start + count))


def typescript(count: int, keyword: str = "class", name: str = "Big") -> str:
    return f"export {keyword} {name} {{\n" + _members("  m{i}(): void {{}}", count) + "\n}\n"


def java(count: int, keyword: str = "class", name: str = "Big") -> str:
    return f"public {keyword} {name} {{\n" + _members("    void m{i}() {{}}", count) + "\n}\n"


def kotlin(count: int, keyword: str = "class", name: str = "Big") -> str:
    return f"{keyword} {name} {{\n" + _members("    fun m{i}() {{}}", count) + "\n}\n"


def csharp(count: int, keyword: str = "class", name: str = "Big") -> str:
    return f"public {keyword} {name}\n{{\n" + _members("    void M{i}() {{ }}", count) + "\n}\n"


def swift(count: int, keyword: str = "class", name: str = "Big") -> str:
    return f"{keyword} {name} {{\n" + _members("    func m{i}() {{}}", count) + "\n}\n"


def php(count: int, keyword: str = "class", name: str = "Big") -> str:
    return f"<?php\n{keyword} {name} {{\n" + _members("    function m{i}() {{}}", count) + "\n}\n"


def cpp(count: int, keyword: str = "class", name: str = "Big") -> str:
    return f"{keyword} {name} {{\npublic:\n" + _members("    void m{i}();", count) + "\n};\n"


# language -> (family, the extension of its file, the file's text for a type of count members, the label of its notes)
SEVEN = {
    "typescript": ("js", ".ts", typescript, "JavaScript/TypeScript"),
    "java": ("jvm", ".java", java, "Java"),
    "kotlin": ("jvm", ".kt", kotlin, "Kotlin"),
    "csharp": ("csharp", ".cs", csharp, "C#"),
    "swift": ("swift", ".swift", swift, "Swift"),
    "php": ("php", ".php", php, "PHP"),
    "cpp": ("cpp", ".hpp", cpp, "C++"),
}
LANGUAGES = "language: [typescript, java, kotlin, csharp, swift, php, cpp, go, python]\n"
