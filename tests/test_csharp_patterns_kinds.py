"""Forbidden patterns for C#: the built-in dangerous calls Process.Start with a shell, BinaryFormatter,
Assembly.Load and CSharpScript, and SqlCommand with concatenated text (sections 2 to 5, split out of
tests/test_csharp_patterns.py, whose docstring describes the rules)."""
import pytest

from headrace.checkers.patterns import ForbiddenPatternChecker

from test_csharp_patterns import (PRESET, SHELL, FORMATTER, ASSEMBLY, SCRIPT, SQL, DIAGNOSTICS, BINARY, REFLECTION,
                                  SCRIPTING, SQLCLIENT, _message, _guard, _calls, _names, _in_method)


# ---------- 2. Process.Start with a shell ----------

@pytest.mark.parametrize("usings, body", [
    (DIAGNOSTICS, 'Process.Start("cmd.exe", "/c " + command);'),
    (DIAGNOSTICS, 'Process.Start("CMD", "/C dir");'),
    (DIAGNOSTICS, 'Process.Start("/bin/bash", $"-c \\"{command}\\"");'),
    (DIAGNOSTICS, 'Process.Start("sh", @"-c ls");'),
    (DIAGNOSTICS, 'Process.Start(\n            "bash",\n            "-c " + command);'),
    ("", 'System.Diagnostics.Process.Start("cmd", "/c " + command);'),
    ("", 'global::System.Diagnostics.Process.Start("cmd", "/c " + command);'),
    (DIAGNOSTICS, 'var p = new ProcessStartInfo("cmd.exe", "/c " + command);'),
    (DIAGNOSTICS, 'var p = new ProcessStartInfo { FileName = "bash", Arguments = "-c " + command };'),
    (DIAGNOSTICS, 'var p = new ProcessStartInfo() { Arguments = $"/c {command}", FileName = "cmd.exe" };'),
    (DIAGNOSTICS, 'ProcessStartInfo p = new() { FileName = "/bin/sh", Arguments = "-c x" };'),
    ("using static System.Diagnostics.Process;\n", 'Start("cmd", "/c " + command);'),
    ("using P = System.Diagnostics.Process;\n", 'P.Start("cmd", "/c " + command);'),
    ("using SD = System.Diagnostics;\n", 'SD.Process.Start("cmd", "/c " + command);'),
    ("global using System.Diagnostics;\n", 'Process.Start("cmd", "/c " + command);'),
])
def test_process_start_with_a_shell_is_reported(usings, body):
    code = _in_method(usings, body)
    line = usings.count("\n") + 6
    assert _calls(code) == [(line, _message("Process.Start with a shell"))]


@pytest.mark.parametrize("body", [
    'Process.Start("cmd", /* note */ "/c " + command);',
    'Process.Start(/* the shell */ "cmd", "/c " + command);',
    'Process.Start("cmd", // run it\n            "/c " + command);',
    'var p = new ProcessStartInfo("cmd" /* shell */, "/c " + command);',
    'var p = new ProcessStartInfo { FileName = /* shell */ "bash", Arguments = "-c " /* flag */ + command };',
])
def test_a_comment_between_the_arguments_of_a_shell_call_hides_nothing(body):
    """C-3: the arguments are read with their comments taken out; mutant: read them from the raw source"""
    assert _names(_in_method(DIAGNOSTICS, body)) == ["Process.Start with a shell"]


@pytest.mark.parametrize("body, reported", [
    ('var p = new ProcessStartInfo(fileName: "cmd", arguments: "/c " + command);', True),
    ('var p = new ProcessStartInfo(arguments: "/c " + command, fileName: "cmd");', True),
    ('Process.Start(fileName: "cmd", arguments: "/c " + command);', True),
    ('Process.Start(arguments: "-c " + command, fileName: "bash");', True),
    ('Process.Start("cmd", arguments: "/c " + command);', True),
    ('Process.Start(fileName: "git", arguments: "/c " + command);', False),
    ('Process.Start(fileName: "cmd", arguments: "/k dir");', False),
    ('Process.Start(fileName: "cmd");', False),
])
def test_named_arguments_of_a_shell_call_are_bound_by_name(body, reported):
    """C-4: fileName: and arguments: bind by name, in any order, in Process.Start and new ProcessStartInfo(...);
    mutant: read the arguments by position with their name: prefix"""
    assert _names(_in_method(DIAGNOSTICS, body)) == (["Process.Start with a shell"] if reported else [])


def test_the_suggestion_of_a_shell(tmp_path):
    guard = _guard(tmp_path, PRESET)
    result = guard.check_new_code("src/C.cs", _in_method(DIAGNOSTICS, 'Process.Start("cmd", "/c x");'))
    assert [(v.message, v.suggestion, v.severity) for v in result.violations if v.type == "pattern"] == [
        (_message("Process.Start with a shell"), SHELL, "warning")]


def test_a_file_declared_in_the_namespace_uses_the_simple_name():
    code = 'namespace System.Diagnostics.Tools;\nclass C { void M() { Process.Start("cmd", "/c x"); } }\n'
    assert _names(code) == ["Process.Start with a shell"]


@pytest.mark.parametrize("usings, body", [
    (DIAGNOSTICS, 'Process.Start("git", "status");'),
    (DIAGNOSTICS, 'Process.Start("cmd.exe");'),
    (DIAGNOSTICS, 'Process.Start("pwsh", "-Command " + command);'),
    (DIAGNOSTICS, 'Process.Start("powershell", "-Command " + command);'),
    (DIAGNOSTICS, 'Process.Start("powershell", "-c " + command);'),
    (DIAGNOSTICS, 'Process.Start("zsh", "-c " + command);'),
    (DIAGNOSTICS, 'Process.Start("cmd", "/k echo /c");'),
    (DIAGNOSTICS, 'Process.Start("notepad", "/c");'),
    (DIAGNOSTICS, 'Process.Start("cmd", "/k dir");'),
    (DIAGNOSTICS, 'Process.Start(fileName, arguments);'),
    (DIAGNOSTICS, 'Process.Start(shell, "/c " + command);'),
    (DIAGNOSTICS, 'var p = new ProcessStartInfo("cmd.exe");'),
    (DIAGNOSTICS, 'var p = new ProcessStartInfo { FileName = "cmd.exe" };'),
    (DIAGNOSTICS, 'var p = new ProcessStartInfo { FileName = "git", Arguments = "-c core.x=y status" };'),
    # Separate statements are not followed (documented)
    (DIAGNOSTICS, 'var p = new ProcessStartInfo();\n        p.FileName = "cmd";\n        p.Arguments = "/c x";'),
    # Unbound: no using of System.Diagnostics, another receiver, a type or alias of the same name
    ("", 'Process.Start("cmd", "/c " + command);'),
    (DIAGNOSTICS, 'MyApp.Process.Start("cmd", "/c x");'),
    (DIAGNOSTICS, 'this.Process.Start("cmd", "/c x");'),
    (DIAGNOSTICS, 'runner.Process.Start("cmd", "/c x");'),
    (DIAGNOSTICS + "using Process = MyApp.Runner;\n", 'Process.Start("cmd", "/c x");'),
    # Text about code
    (DIAGNOSTICS, '// Process.Start("cmd", "/c x");'),
    (DIAGNOSTICS, 'var s = "Process.Start(\\"cmd\\", \\"/c x\\")";'),
    (DIAGNOSTICS, 'var s = nameof(Process.Start);'),
])
def test_these_are_no_process_start_with_a_shell(usings, body):
    """Mutants: _GO_SHELLS as the shell list reports powershell and zsh; a flag looked for anywhere in the arguments,
    not as their first word, reports /k echo /c; binding Process without a using reports the bare call"""
    assert _calls(_in_method(usings, body)) == []


def test_a_type_of_the_same_name_hides_the_class():
    code = DIAGNOSTICS + 'class Process { static void Start(string a, string b) { } }\n' \
                         'class C { void M() { Process.Start("cmd", "/c x"); } }\n'
    assert _calls(code) == []


def test_a_static_method_of_the_same_name_is_no_call_where_declared():
    code = "using static System.Diagnostics.Process;\nclass C\n{\n" \
           '    static void Start(string a, string b) { }\n    void M() { Start("cmd", "/c x"); }\n}\n'
    assert _calls(code) == [(5, _message("Process.Start with a shell"))]


# ---------- 3. BinaryFormatter ----------

def test_a_construction_and_a_deserialize_are_reported():
    code = _in_method(BINARY, "var f = new BinaryFormatter();\n        var o = f.Deserialize(stream);")
    assert _calls(code) == [(7, _message("BinaryFormatter.Deserialize")), (8, _message("BinaryFormatter.Deserialize"))]


@pytest.mark.parametrize("usings, body, count", [
    (BINARY, "var o = (T)new BinaryFormatter().Deserialize(s);", 2),
    (BINARY, "BinaryFormatter f = new();", 1),
    (BINARY, "IFormatter f = new BinaryFormatter { Binder = b };", 1),
    ("", "var f = new System.Runtime.Serialization.Formatters.Binary.BinaryFormatter();", 1),
    ("using BF = System.Runtime.Serialization.Formatters.Binary.BinaryFormatter;\n", "var f = new BF();", 1),
])
def test_every_construction_of_a_binary_formatter_is_reported(usings, body, count):
    assert _names(_in_method(usings, body)) == ["BinaryFormatter.Deserialize"] * count


@pytest.mark.parametrize("member, name", [
    ("public BinaryFormatter F { get; } = new();", "BinaryFormatter.Deserialize"),
    ("public BinaryFormatter F { get; init; } = new();", "BinaryFormatter.Deserialize"),
    ("private static BinaryFormatter F { get; set; } = new() { Binder = b };", "BinaryFormatter.Deserialize"),
    ('ProcessStartInfo P { get; } = new() { FileName = "cmd", Arguments = "/c x" };', "Process.Start with a shell"),
])
def test_a_property_initialised_with_a_target_typed_new_is_a_construction(member, name):
    """C-5: a property of the class's type with an accessor list and = new() constructs it, as a field does; mutant:
    variables and fields only"""
    code = BINARY + DIAGNOSTICS + "namespace App;\nclass C\n{\n    " + member + "\n}\n"
    assert _calls(code) == [(6, _message(name))]


FORMATTER_FILE = BINARY + """namespace App;
class C
{
    private readonly XmlSerializer _xml = new XmlSerializer(typeof(T));
    private IFormatter _formatter;
    public BinaryFormatter Shared { get; } = new();
    void M(Stream s, JsonSerializer json, IFormatter given)
    {
        var f = new BinaryFormatter();
        f.Deserialize(s);
        IFormatter i = new BinaryFormatter();
        i.Deserialize(s);
        _formatter.Deserialize(s);
        given.Deserialize(s);
        Shared.Deserialize(s);
        this.Shared.Deserialize(s);
        unknown.Deserialize(s);
        var u = Get();
        u.Deserialize(s);
        (T)new BinaryFormatter().Deserialize(s);
        json.Deserialize(reader);
        _xml.Deserialize(s);
        this._xml.Deserialize(s);
        JsonSerializer serializer = new JsonSerializer();
        serializer.Deserialize(new BsonReader(new MemoryStream(bson)), typeof(T));
        var other = new DataContractSerializer(typeof(T));
        other.Deserialize(s);
    }
}
"""


def test_a_deserialize_is_bound_to_the_declaration_of_its_receiver():
    """RR-4 (Newtonsoft's DeserializeComparisonBenchmarks.cs:325): in a file that constructs a BinaryFormatter, a
    .Deserialize( whose receiver the file declares with a type other than BinaryFormatter or IFormatter (a local,
    var = new X(...), a field, a property, a parameter) is not reported; a receiver declared as BinaryFormatter or
    IFormatter, one the file does not declare, one declared var with an initializer other than new X(...) (unknown
    type) and new BinaryFormatter().Deserialize( stay reported; mutants: the file rule alone; var counted as known
    (R2B-9: u.Deserialize lost)"""
    lines = FORMATTER_FILE.split("\n")
    found = [line for line, _ in _calls(FORMATTER_FILE)]
    assert [lines[line - 1].strip() for line in found] == [
        "public BinaryFormatter Shared { get; } = new();", "var f = new BinaryFormatter();", "f.Deserialize(s);",
        "IFormatter i = new BinaryFormatter();", "i.Deserialize(s);", "_formatter.Deserialize(s);",
        "given.Deserialize(s);", "Shared.Deserialize(s);", "this.Shared.Deserialize(s);", "unknown.Deserialize(s);",
        "u.Deserialize(s);", "(T)new BinaryFormatter().Deserialize(s);", "(T)new BinaryFormatter().Deserialize(s);"]


def test_the_suggestion_of_a_formatter():
    finding = ForbiddenPatternChecker({"dangerous_calls": True}).check(
        _in_method(BINARY, "var f = new BinaryFormatter();"), "csharp")[0]
    assert finding.suggestion == FORMATTER


def test_a_deserialize_before_every_construction_is_named_by_the_first():
    code = _in_method(BINARY, "var o = f.Deserialize(s);\n        f = new BinaryFormatter();")
    assert _calls(code) == [(7, _message("BinaryFormatter.Deserialize")), (8, _message("BinaryFormatter.Deserialize"))]


@pytest.mark.parametrize("usings, body", [
    # No construction in the file: another serializer's Deserialize
    (BINARY, "var o = serializer.Deserialize(reader);"),
    ("using System.Text.Json;\n", "var o = JsonSerializer.Deserialize<T>(json);"),
    # Unbound, or text about code
    ("", "var f = new BinaryFormatter();"),
    (BINARY, "// var f = new BinaryFormatter();"),
    (BINARY, "var t = typeof(BinaryFormatter);"),
    (BINARY, "var n = nameof(BinaryFormatter);"),
])
def test_these_are_no_binary_formatter_findings(usings, body):
    assert _calls(_in_method(usings, body)) == []


# ---------- 4. Assembly.Load and CSharpScript ----------

@pytest.mark.parametrize("usings, body, name", [
    (REFLECTION, "var a = Assembly.Load(bytes);", "Assembly.Load"),
    (REFLECTION, "var a = Assembly.LoadFrom(path);", "Assembly.LoadFrom"),
    (REFLECTION, "var a = Assembly.LoadFile(path);", "Assembly.LoadFile"),
    (REFLECTION, "var a = Assembly.UnsafeLoadFrom(path);", "Assembly.UnsafeLoadFrom"),
    (REFLECTION, "var a = Assembly.LoadWithPartialName(name);", "Assembly.LoadWithPartialName"),
    ("", "var a = System.Reflection.Assembly.Load(name);", "Assembly.Load"),
    ("using static System.Reflection.Assembly;\n", "var a = LoadFrom(path);", "Assembly.LoadFrom"),
    (SCRIPTING, "var r = await CSharpScript.EvaluateAsync(code);", "CSharpScript.EvaluateAsync"),
    (SCRIPTING, "var r = await CSharpScript.EvaluateAsync<int>(code, options);", "CSharpScript.EvaluateAsync"),
    (SCRIPTING, "var s = await CSharpScript.RunAsync(code);", "CSharpScript.RunAsync"),
    (SCRIPTING, "var s = CSharpScript.Create<Dictionary<string, int>>(code);", "CSharpScript.Create"),
])
def test_assembly_loads_and_scripts_are_reported(usings, body, name):
    assert _names(_in_method(usings, body)) == [name]


def test_the_suggestions_of_assembly_loads_and_scripts():
    checker = ForbiddenPatternChecker({"dangerous_calls": True})
    assert checker.check(_in_method(REFLECTION, "Assembly.Load(b);"), "csharp")[0].suggestion == ASSEMBLY
    assert checker.check(_in_method(SCRIPTING, "CSharpScript.RunAsync(c);"), "csharp")[0].suggestion == SCRIPT


@pytest.mark.parametrize("usings, body", [
    (REFLECTION, "var a = Assembly.GetExecutingAssembly();"),
    (REFLECTION, "var a = typeof(C).Assembly.GetTypes();"),
    (REFLECTION, "var a = MyApp.Assembly.Load(name);"),
    (REFLECTION, "var a = context.LoadFromAssemblyPath(path);"),
    ("", "var a = Assembly.Load(name);"),
    (SCRIPTING, "var r = Script.EvaluateAsync(code);"),
    ("", "var r = CSharpScript.EvaluateAsync(code);"),
    (REFLECTION, "var n = nameof(Assembly.Load);"),
])
def test_these_are_no_assembly_loads_or_scripts(usings, body):
    assert _calls(_in_method(usings, body)) == []


def test_a_declaration_of_a_method_of_the_same_name_is_no_call():
    code = "using static System.Reflection.Assembly;\nclass C\n{\n    public static object Load(string n) => null;\n" \
           "    public static object\n        LoadFile(string n) { return null; }\n}\n"
    assert _calls(code) == []


# ---------- 5. SqlCommand with concatenated text ----------

@pytest.mark.parametrize("usings, body", [
    (SQLCLIENT, 'var c = new SqlCommand("SELECT * FROM t WHERE id = " + id, connection);'),
    ("using System.Data.SqlClient;\n", 'var c = new SqlCommand($"SELECT * FROM t WHERE id = {id}");'),
    (SQLCLIENT, 'var c = new SqlCommand($@"SELECT {column} FROM t");'),
    (SQLCLIENT, 'var c = new SqlCommand($$"""SELECT {x} FROM {{table}}""");'),
    ("", 'var c = new Microsoft.Data.SqlClient.SqlCommand("DELETE FROM " + table);'),
    (SQLCLIENT, 'command.CommandText = "DELETE FROM t WHERE id = " + id;'),
    ("using System.Data.Common;\n", 'command.CommandText = $"DELETE FROM t WHERE id = {id}";'),
    (SQLCLIENT, 'var c = new SqlCommand { CommandText = "SELECT " + column, Connection = connection };'),
    (SQLCLIENT, 'command.CommandText = "SELECT " + column\n            + " FROM t";'),
    # Parentheses around the whole text are taken off
    (SQLCLIENT, 'command.CommandText = ("SELECT " + column);'),
])
def test_sql_command_text_built_from_values_is_reported(usings, body):
    assert _names(_in_method(usings, body)) == ["SqlCommand with concatenated text"]


@pytest.mark.parametrize("body, reported", [
    ('command.CommandText += " WHERE id = " + id;', True),
    ("command.CommandText += id;", True),
    ('command.CommandText += $" WHERE id = {id}";', True),
    ('command.CommandText += " ORDER BY id";', False),
    ('command.CommandText += " ORDER BY " + "id";', False),
    ('command.CommandText += $" ORDER BY id";', False),
])
def test_command_text_plus_equals_is_the_concatenation_of_the_old_text_and_the_value(body, reported):
    """C-2: CommandText += rhs is CommandText = CommandText + rhs: a value after += (a lone variable included) is
    reported, a literal stays silent; mutant: accept = only"""
    assert _names(_in_method(SQLCLIENT, body)) == (["SqlCommand with concatenated text"] if reported else [])


def test_command_text_in_a_file_that_constructs_a_sql_command_is_reported():
    code = _in_method("", 'var c = new System.Data.SqlClient.SqlCommand();\n'
                          '        c.CommandText = "SELECT " + column;')
    assert _calls(code) == [(7, _message("SqlCommand with concatenated text"))]


def test_the_suggestion_of_sql():
    finding = ForbiddenPatternChecker({"dangerous_calls": True}).check(
        _in_method(SQLCLIENT, 'command.CommandText = "x" + y;'), "csharp")[0]
    assert finding.suggestion == SQL


@pytest.mark.parametrize("usings, body", [
    (SQLCLIENT, 'var c = new SqlCommand("SELECT 1", connection);'),
    (SQLCLIENT, 'var c = new SqlCommand($"SELECT 1");'),
    (SQLCLIENT, 'var c = new SqlCommand($"SELECT {{literal}}");'),
    (SQLCLIENT, 'var c = new SqlCommand($$"""SELECT {literal}""");'),
    (SQLCLIENT, 'var c = new SqlCommand("SELECT " + "1");'),
    (SQLCLIENT, 'var c = new SqlCommand(@"SELECT " + \'x\');'),
    (SQLCLIENT, "var c = new SqlCommand(query, connection);"),
    (SQLCLIENT, "var c = new SqlCommand(Build(a + b), connection);"),
    (SQLCLIENT, "var c = new SqlCommand();"),
    (SQLCLIENT, 'command.CommandText = "SELECT 1";'),
    (SQLCLIENT, "command.CommandText = query;"),
    (SQLCLIENT, 'var same = command.CommandText == "a" + b;'),
    # An increment is no concatenation
    (SQLCLIENT, 'command.CommandText = ++count > 1 ? "SELECT 1" : "SELECT 2";'),
    # A file that neither binds the SQL namespaces nor constructs a SqlCommand
    ("using System.Data;\n", 'command.CommandText = "SELECT " + column;'),
    ("", 'var c = new SqlCommand("SELECT " + column);'),
])
def test_these_are_no_sql_findings(usings, body):
    assert _calls(_in_method(usings, body)) == []
