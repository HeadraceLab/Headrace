"""The shared samples of the Java and Kotlin recognizer tests: the Java and Kotlin sources, the Kotlin
properties, the line helper and the scan helper (split out of tests/test_jvm_symbols.py for it and its
parts)."""
from pathlib import Path

from headrace.scanner import ProjectScanner


def line_of(text: str, needle: str) -> int:
    """The line (1-based) of the first occurrence of needle"""
    index = text.index(needle)
    return text.count("\n", 0, index) + 1


JAVA = '''package com.example.guard;

import java.util.List;
import java.util.*;
import static java.util.Collections.emptyList;

/**
 * Javadoc mentions public void javadocMethod() {} and class FakeDoc
 */
@Service
@SuppressWarnings({"unchecked", "rawtypes"})
public class ArchitectureManager<T> extends Base implements Runnable {
    private static final String NAME = "class NotAClass";
    public static final int MAX_SIZE = 10, MIN_SIZE = 1;
    static final int[] PRIMES = {2, 3, 5};
    private static final long serialVersionUID = 1L;
    private final List<String> items = new ArrayList<>();
    static final Map<String, Integer> lookup = Map.of("a", 1);
    private final Runnable task = new Thread(() -> { work(); });

    public ArchitectureManager() {
        super();
    }

    @Override
    public final void run() {
        Runnable r = new Runnable() {
            public void inner() {}
        };
        String block = """
            void fakeInBlock() {}
            """;
    }

    @SuppressWarnings({"unchecked"})
    public synchronized <R> List<Map<String, R>>
            collect(R seed) throws Exception {
        return null;
    }

    protected abstract String[] names();

    static native void nativeCall();

    enum Mode { FAST, SLOW }

    record Point(int x, int y) {
        Point {
            if (x < 0) throw new IllegalArgumentException();
        }
    }

    static {
        init();
    }
}

interface Auditor {
    int LIMIT = 3;

    void audit();

    default boolean enabled() {
        return true;
    }
}

@interface Audit {
    String value() default "";
}
'''

KOTLIN = '''@file:JvmName("Pipelines")
package org.example.pipeline

import kotlin.math.sqrt
import kotlinx.coroutines.flow.*
import org.example.util.Helper as H

/** The doc mentions fun docFun() and class DocClass */
const val MAX_RETRIES = 3
private const val defaultName = "x"

data class AnomalyRecord(val score: Double)

fun interface Callback {
    fun call()
}

object Singleton {
    const val LIMIT = 10
    fun f() {}
}

enum class Mode { FAST, SLOW }

sealed interface Shape

annotation class Audit

class Pipeline {
    companion object {
        fun create(): Pipeline = Pipeline()
    }

    @Deprecated("x")
    @Suppress("UNUSED")
    suspend fun processEvents() {
        val s = "class InString fun inString() ${ "class InTemplate" }"
        val k = Pipeline::class
        fun localHelper() = 1
    }
}

class Factory {
    companion object Builder {
        fun build() = Factory()
    }
}

fun String.shout(): String = uppercase()
fun <T> List<T>.second(): T = this[1]
private inline fun <reified R> rf(): R? = null
fun `adds two numbers`() {}

fun main() {
    // On three lines: the Kotlin grammar cannot read a one-line object with a member (see test_jvm_sizes)
    val anon = object : Runnable {
        override fun run() {}
    }
}
'''


PROPERTIES = '''package a

const val MAX = 3
val defaultName = "x val notAProperty"
var counter: Int = 0
private val lazyValue by lazy { compute() }
val String.lastChar: Char get() = this[length - 1]
val <T> List<T>.second: T get() = this[1]
@JvmField val shared = Any()
lateinit var late: String
val `odd name` = 1

class Holder(val id: Int, var label: String) {
    val size = 1
    companion object {
        const val LIMIT = 2
    }
}

fun main() {
    val local = 1
    var other = 2
    val (left, right) = pair
}

object Config {
    val url = "u"
}
'''


def _scan(root: Path, language: str, use_tree_sitter: bool):
    scanner = ProjectScanner(root, language, gitignore=None)
    scanner._use_tree_sitter = use_tree_sitter and scanner._use_tree_sitter
    # the floors, so the short functions of the samples are hashed (the scan hashes at the body check's thresholds)
    scanner.content_thresholds = (4, 20)
    return scanner.scan()
