"""Ruling P1d (row F7): a method the language itself marks as an override is not name-checked, as the C++ checker
already exempts methods marked override or final: the base dictates the name (ANTLR listener methods such as
enterAlter_table, Python's dunder protocol implemented in Java). The markers: Java `@Override` (by its simple name, so
`@java.lang.Override` too, with or without other annotations, on the method's line or above it), the `override`
modifier of Kotlin, C# and Swift (with other modifiers: `sealed override`, `override class func`), PHP's
`#[\\Override]` attribute (alone or in an attribute group, with or without the backslash). A method without the
marker keeps its finding; class and constant findings are unchanged.

Mutant: each language's marker condition removed in turn (that language's test fails).
"""
import pytest

from headrace.checkers.naming import NamingChecker

JAVA = """class Listener extends BaseListener {
    @Override public void enterAlter_table(Ctx c) {}
    @Override
    public void exitAlter_table(Ctx c) {}
    @Deprecated @Override public void enterCreate_table(Ctx c) {}
    @java.lang.Override
    @SuppressWarnings("unchecked")
    public void exitCreate_table(Ctx c) {}
    public void visit_unmarked() {}
}
"""
KOTLIN = """class Listener : BaseListener() {
    override fun enter_alter_table(c: Ctx) {}
    public override fun exit_alter_table(c: Ctx) {}
    final override suspend fun enter_create_table(c: Ctx) {}
    @Suppress("unused") override fun exit_create_table(c: Ctx) {}
    fun visit_unmarked() {}
}
"""
CSHARP = """namespace App
{
    class Listener : BaseListener
    {
        public override void visit_create_table() {}
        public sealed override void visit_alter_table() {}
        protected override async Task visit_drop_table() {}
        public void visit_unmarked() {}
    }
}
"""
SWIFT = """class Controller: UIViewController {
    override func Visit_create_table() {}
    override class func Visit_alter_table() {}
    public override func Visit_drop_table() {}
    @objc override dynamic func Visit_rename_table() {}
    func Visit_unmarked() {}
}
"""
PHP = """<?php
class Table extends WP_List_Table {
    #[\\Override]
    public function column_default($item) {}
    #[\\Override, \\Deprecated]
    public function column_title($item) {}
    #[Foo(1), Override]
    public function column_date($item) {}
    #[Override] public function column_author($item) {}
    public function column_unmarked($item) {}
}
"""


@pytest.mark.parametrize("language, code, path, unmarked", [
    ("java", JAVA, "src/Listener.java", "visit_unmarked"),
    ("kotlin", KOTLIN, "src/Listener.kt", "visit_unmarked"),
    ("csharp", CSHARP, "src/App/Listener.cs", "visit_unmarked"),
    ("swift", SWIFT, "Sources/App/Controller.swift", "Visit_unmarked"),
    ("php", PHP, "src/Table.php", "column_unmarked"),
], ids=["java", "kotlin", "csharp", "swift", "php"])
def test_a_marked_override_is_not_name_checked(language, code, path, unmarked):
    found = [v.message for v in NamingChecker({}, language).check(code, path)]
    assert found == [f"function name '{unmarked}' does not follow the naming convention"]


def test_a_php_attribute_of_another_name_is_no_marker():
    code = "<?php\nclass T extends B {\n    #[\\App\\Override]\n    public function column_x($item) {}\n}\n"
    found = [v.message for v in NamingChecker({}, "php").check(code, "src/T.php")]
    assert found == ["function name 'column_x' does not follow the naming convention"]


# The other side (rework after the review, lead's ruling 5): what only looks like the marker, or marks something else,
# exempts nothing. Mutants of the review: any annotation containing Override; a PHP attribute that starts with
# Override; C# virtual/new, Kotlin open/abstract, Swift final/open exempting as well; marked types not checked
@pytest.mark.parametrize("language, code, path, expected", [
    ("java", "class A extends B {\n    @NoOverride public void visit_one() {}\n"
             "    @Overrides public void visit_two() {}\n}\n", "src/A.java", ["visit_one", "visit_two"]),
    ("java", "@Override\nclass bad_name extends B {\n}\n", "src/bad_name.java", ["class:bad_name"]),
    ("kotlin", "open class A : B() {\n    open fun visit_one() {}\n    abstract fun visit_two()\n}\n", "src/A.kt",
     ["visit_one", "visit_two"]),
    ("csharp", "namespace App\n{\n    class A : B\n    {\n        public virtual void visit_one() {}\n"
               "        public new void visit_two() {}\n    }\n}\n", "src/App/A.cs", ["visit_one", "visit_two"]),
    ("swift", "class A: B {\n    final func Visit_one() {}\n    open func Visit_two() {}\n}\n",
     "Sources/App/A.swift", ["Visit_one", "Visit_two"]),
    ("php", "<?php\nclass A extends B {\n    #[OverrideFoo]\n    public function column_one($item) {}\n"
            "    #[\\OverrideFoo(1)]\n    public function column_two($item) {}\n}\n", "src/A.php",
     ["column_one", "column_two"]),
], ids=["java-look-alike", "java-marked-type", "kotlin-open-abstract", "csharp-virtual-new", "swift-final-open",
        "php-look-alike"])
def test_what_is_not_the_marker_exempts_nothing(language, code, path, expected):
    found = []
    for v in NamingChecker({}, language).check(code, path):
        if v.message.startswith("function name"):
            found.append(v.message.split("'")[1])
        elif v.message.startswith("class name"):
            found.append("class:" + v.message.split("'")[1])
    assert found == expected
