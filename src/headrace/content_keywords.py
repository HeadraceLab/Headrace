"""
Content keywords - the keywords of each language family that the normalisation of content_hash keeps literal, and the
primitive type words it renumbers like every other type name

Split out of content_hash.py unchanged; content_hash re-exports every name. It imports only r_records and
masking_lexicon (Kotlin's hard keywords) from Headrace.
"""
import keyword

from .masking_lexicon import HARD_KEYWORDS
from .r_records import KEYWORDS as _R_KEYWORDS

# Primitive type keywords: identifiers here, renumbered like every type name. No keyword table holds one, except
# where the family's grammar uses the word for something else than a type (KEYWORD_NOT_TYPE)
PRIMITIVE_TYPES = frozenset(
    "int long short byte char boolean bool float double void unsigned signed decimal string object dynamic number any "
    "unknown never auto".split())

# The primitive type words a family keeps as keywords: JS void is an operator, Kotlin object declares a singleton,
# Swift dynamic is a declaration modifier (it is in swift_symbols._LOWER_KEYWORDS)
KEYWORD_NOT_TYPE = {"js": frozenset({"void"}), "jvm": frozenset({"object"}), "swift": frozenset({"dynamic"})}
_C_LIKE = ("if else for while do switch case default break continue return goto try catch finally throw new this "
           "super true false null")
# The JVM family's keywords: Java's, Kotlin's hard keywords (read from the lexicon, where they are written once:
# masking_lexicon.HARD_KEYWORDS; the lead's ruling P3 of 2026-12-18), and Kotlin's soft keywords and modifiers
_JAVA_KEYWORDS = frozenset(
    "abstract assert break case catch class const continue default do else enum extends final finally for goto if "
    "implements import instanceof interface native new package private protected public return static strictfp "
    "super switch synchronized this throw throws transient try volatile while true false null".split())
_KOTLIN_SOFT_KEYWORDS = frozenset(
    "by constructor init companion data sealed open override internal lateinit suspend inline reified operator "
    "infix tailrec out vararg where get set".split())
# The keywords of each family, kept literal by the normalisation
KEYWORDS = {
    "python": frozenset(keyword.kwlist),
    "js": frozenset(
        "break case catch class const continue debugger default delete do else enum export extends false finally for "
        "function if import in instanceof new null return super switch this throw true try typeof var void while "
        "with yield implements interface let package private protected public static await "
        "of get set as from async undefined readonly abstract declare namespace type keyof infer is satisfies".split()),
    "go": frozenset(
        "break case chan const continue default defer else fallthrough for func go goto if import interface map "
        "package range return select struct switch type var nil true false iota".split()),
    "jvm": _JAVA_KEYWORDS | HARD_KEYWORDS["kotlin"] | _KOTLIN_SOFT_KEYWORDS,
    "rust": frozenset(
        "as async await break const continue crate dyn else enum extern false fn for if impl in let loop match mod "
        "move mut pub ref return self Self static struct super trait true type unsafe use where while union "
        "macro_rules".split()),
    "php": frozenset(
        "__halt_compiler abstract and array as break callable case catch class clone const continue declare default "
        "die do echo else elseif empty enddeclare endfor endforeach endif endswitch endwhile enum eval exit extends "
        "final finally fn for foreach function global goto if implements include include_once instanceof insteadof "
        "interface isset list match namespace new or print private protected public readonly require require_once "
        "return static switch throw trait try unset use var while xor yield parent self true false null $this".split()),
    "csharp": frozenset(
        "abstract as base break case catch checked class const continue default delegate do else enum event explicit "
        "extern false finally fixed for foreach goto if implicit in interface internal is lock namespace new null "
        "operator out override params private protected public readonly ref return sealed sizeof stackalloc static "
        "struct switch this throw true try typeof unchecked unsafe using virtual volatile while "
        "async await var yield get set init value when where with and or not record partial global nameof".split()),
    "swift": frozenset(
        "actor as associatedtype async await borrowing break case catch class consuming continue convenience default "
        "defer deinit didSet do dynamic else enum extension fallthrough false fileprivate final for func get guard if "
        "import in indirect infix init inout internal is lazy let macro mutating nil nonisolated nonmutating open "
        "operator optional override package postfix precedencegroup prefix private protocol public repeat required "
        "rethrows return self set static struct subscript super switch throw throws true try typealias unowned var "
        "weak where while willSet _ Self".split()),
    "cpp": frozenset(
        "alignas alignof and and_eq asm break case catch class compl concept const consteval constexpr constinit "
        "continue decltype default delete do else enum explicit export extern false for friend goto if inline "
        "mutable namespace new noexcept not not_eq nullptr operator or or_eq private protected public register "
        "requires return sizeof static static_assert struct switch template this thread_local throw true try typedef "
        "typeid typename union using virtual volatile while xor xor_eq override final co_await co_return co_yield "
        "static_cast dynamic_cast reinterpret_cast const_cast".split()),
    "r": _R_KEYWORDS,
}
