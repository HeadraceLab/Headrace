"""The sample sources of tests/test_review4_k4_scanner_languages.py (treatment T3 of design G-tests): one realistic
file per language with the functions, classes and dependencies the scanner must find (SAMPLES), the top-level functions
of each language, and the languages whose tree-sitter path is compared with the regex path. Moved here unchanged from
that test file."""

RUST = r'''//! The module doc mentions fn fake_doc() and struct FakeDoc
use std::collections::{HashMap, HashSet};
use std::io::{self, Read};
use crate::engine::scheduler as sched;
use super::*;
extern crate serde;

/// Task queue. fn not_a_fn()
pub struct TaskQueue<T> {
    items: Vec<T>,
}

pub enum Regime {
    Normal,
    Critical,
}

pub trait Runner {
    fn run(&self) -> i32;
}

impl<T> TaskQueue<T> {
    pub fn new() -> Self {
        let s = "struct InString; fn in_string()";
        let c = '{';
        TaskQueue { items: Vec::new() }
    }

    pub(crate) fn len(&self) -> usize {
        self.items.len()
    }
}

fn helper<'a>(x: &'a str) -> &'a str {
    x
}
'''

GO = '''// Package demo: func FakeComment() and type FakeType struct
package demo

import (
\t"fmt" // (see docs)
\tlog "github.com/sirupsen/logrus"
\t_ "embed"
)

import "os"

type (
\tConfig struct {
\t\tName string
\t}
\tStore interface {
\t\tGet(key string) (string, error)
\t}
)

type Box[T any] struct{ v T }

type ID int

func (c *Config) Validate() error {
\tmsg := "func InString() type Fake struct"
\tfmt.Println(msg, `import "rawfake"`)
\treturn nil
}

func NewConfig() *Config {
\treturn &Config{}
}
'''

JAVA = '''package com.example.guard;

import java.util.List;
import java.util.*;
import static java.util.Collections.emptyList;

/**
 * Javadoc mentions public void javadocMethod() {} and import fake.Pkg;
 */
@Service
public class ArchitectureManager<T> extends Base implements Runnable {
    private static final String NAME = "class NotAClass";
    private final List<String> items = new ArrayList<>();

    public ArchitectureManager() {
        super();
    }

    @Override
    public final void run() {
        Runnable r = new Runnable() {
            public void inner() {}
        };
    }

    @SuppressWarnings("unchecked")
    public synchronized <R> List<Map<String, R>> collect(R seed) throws Exception {
        return null;
    }

    protected abstract String[] names();

    static native void nativeCall();

    enum Mode { FAST, SLOW }

    record Point(int x, int y) {}
}

interface Auditor {
    void audit();

    default boolean enabled() {
        return true;
    }
}
'''

CPP = r'''// void commentFunc(); class CommentClass
#include <vector>
#  include "estimator.h"
#include"util/math.h"

namespace stats {

template <class T>
class Box {
public:
    Box();
    ~Box();
    T get() const;
    friend class Other;
    bool operator==(const Box& other) const;

private:
    T value_;
};

class Forward;

struct Point {
    int x;
    int y;
};

enum class Color { Red, Green };

std::vector<int> collect(const char* label);
const char* name();

static long long counter(int x) {
    const char* s = "class InString";
    return x;
}

}  // namespace stats

template <class T>
Box<T>::Box() : value_() {}

int main(int argc, char** argv) {
    return 0;
}
'''

CSHARP = '''using System;
using System.Collections.Generic;
using static System.Math;
using SB = System.Text.StringBuilder;
global using System.Linq;

namespace Example.Governor
{
    /// <summary>public void DocMethod() {}</summary>
    [Serializable]
    public class RuleEngine<T> : IRuleValidator where T : class
    {
        private const string Text = "class NotAClass";

        public int Count { get; set; }

        public RuleEngine() : base()
        {
        }

        ~RuleEngine()
        {
        }

        [Obsolete("x")]
        public async Task<int> EvaluateAsync()
        {
            using (var s = new MemoryStream()) { }
            using var d = new Disposable();
            return 1;
        }

        public string? Describe() => null;

        public T Pick<U>(List<Dictionary<string, U>> source)
        {
            return default;
        }

        public unsafe int[] Buffer()
        {
            return null;
        }
    }

    public struct Vector
    {
    }

    public record Person(string Name);

    public enum Level { Low, High }

    public interface IRuleValidator
    {
        void Validate();
    }
}
'''

PHP = r'''<?php
namespace App\Http;

use App\Models\{User, Order as O};
use Illuminate\Support\Str, Illuminate\Support\Arr;
use \Psr\Log\LoggerInterface;
use function App\Helpers\format;
use const App\Helpers\VERSION;

require_once 'bootstrap/app.php';
include __DIR__ . '/dynamic.php';

// function commentFunc() {}
# class HashComment {}
/* interface BlockComment {} */

trait Loggable {}

enum Suit: string
{
    case Hearts = 'H';
}

interface Handler {}

final class Controller extends Base implements Handler
{
    use Loggable;

    public function index($request)
    {
        $text = "class InString function inString()";
        $cb = function () use ($request) {
            return 1;
        };
        $obj = new class extends Base {};
        return Str::class;
    }

    private static function &build(): array
    {
        return [];
    }
}

function helper() {}
'''

SWIFT = '''import Foundation
@testable import CoreKit
import class UIKit.UIView
import struct Swift.Int
import func Darwin.sqrt

/// The doc mentions func docFunc() and class DocClass
public protocol MetricReporter {
    func report()
}

open class HealthDashboard {
    class func make() -> HealthDashboard { HealthDashboard() }
    public func updateView() {
        let s = "class InString func inString()"
    }
    static func buildGraph() {}
}

struct Point {}
enum Direction { case up }
actor Counter {}
extension HealthDashboard {
    func extra() {}
}
'''

KOTLIN = '''package org.example

import kotlin.math.sqrt
import kotlinx.coroutines.flow.*
import org.example.util.Helper as H

/** The doc mentions fun docFun() and class DocClass */
data class AnomalyRecord(val score: Double)

fun interface Callback {
    fun call()
}

object Singleton {
    fun f() {}
}

class Pipeline {
    companion object Factory {
        fun create(): Pipeline = Pipeline()
    }

    suspend fun processEvents() {
        val s = "class InString fun inString()"
        val k = Pipeline::class
    }
}

fun String.ext(): Int = length
fun <T> List<T>.gen(): T = first()
private inline fun <reified R> rf(): R? = null
'''

# language -> (file name, project language, source, expected functions, classes, imports)
SAMPLES = {
    "rust": ("lib.rs", "rust", RUST,
             ["run", "new", "len", "helper"],
             ["TaskQueue", "Regime", "Runner"],
             ["std::collections::HashMap", "std::collections::HashSet", "std::io", "std::io::Read",
              "crate::engine::scheduler", "super::*", "serde"]),
    "go": ("config.go", "go", GO,
           ["Validate", "NewConfig"],
           ["Config", "Store", "Box"],
           ["fmt", "github.com/sirupsen/logrus", "embed", "os"]),
    "java": ("ArchitectureManager.java", "java", JAVA,
             ["ArchitectureManager", "run", "collect", "names", "nativeCall", "audit", "enabled"],
             ["ArchitectureManager", "Mode", "Point", "Auditor"],
             ["java.util.List", "java.util.*", "java.util.Collections.emptyList"]),
    # The destructor as ~Name, operators by their operator name, the includes with their kind (cpp_symbols)
    "cpp": ("estimator.cpp", "cpp", CPP,
            ["Box", "~Box", "get", "operator==", "collect", "name", "counter", "Box", "main"],
            ["Box", "Point", "Color"],
            ["system:vector", "local:estimator.h", "local:util/math.h"]),
    # The destructor as ~Name, the kinds of using as the entries record them (csharp_symbols)
    "csharp": ("RuleEngine.cs", "csharp", CSHARP,
               ["RuleEngine", "~RuleEngine", "EvaluateAsync", "Describe", "Pick", "Buffer", "Validate"],
               ["RuleEngine", "Vector", "Person", "Level", "IRuleValidator"],
               ["System", "System.Collections.Generic", "static:System.Math", "System.Text.StringBuilder",
                "global:System.Linq"]),
    "php": ("Controller.php", "php", PHP,
            ["index", "build", "helper"],
            ["Loggable", "Suit", "Handler", "Controller"],
            # \ kept, the kind of use function and use const as a prefix, the includes relative to the file, no
            # trait use (php_symbols)
            ["App\\Models\\User", "App\\Models\\Order", "Illuminate\\Support\\Str", "Illuminate\\Support\\Arr",
             "Psr\\Log\\LoggerInterface", "function:App\\Helpers\\format", "const:App\\Helpers\\VERSION",
             "./bootstrap/app.php", "./dynamic.php"]),
    "swift": ("Dashboard.swift", "swift", SWIFT,
              ["report", "make", "updateView", "buildGraph", "extra"],
              ["MetricReporter", "HealthDashboard", "Point", "Direction", "Counter"],
              # the prefixes of swift_symbols: testable: and the declaration kind of import class/struct/func
              ["Foundation", "testable:CoreKit", "class:UIKit.UIView", "struct:Swift.Int", "func:Darwin.sqrt"]),
    "kotlin": ("Pipeline.kt", "kotlin", KOTLIN,
               ["call", "f", "create", "processEvents", "ext", "gen", "rf"],
               ["AnomalyRecord", "Callback", "Singleton", "Pipeline", "Factory"],
               ["kotlin.math.sqrt", "kotlinx.coroutines.flow.*", "org.example.util.Helper"]),
}

# The top-level functions of a sample, where they differ from its functions: Go methods (Validate) are not
# package-level functions; Java has no top-level functions, and Kotlin's are the package-level ones (not the members
# call, f, create and processEvents)
# Rust: the free functions at module level (not the methods of impl and trait blocks; rust_symbols); C# has no free
# functions (csharp_symbols)
TOP_LEVEL_FUNCTIONS = {"go": ["NewConfig"], "java": [], "kotlin": ["ext", "gen", "rf"], "rust": ["helper"],
                       "php": ["helper"], "csharp": [], "swift": [], "cpp": ["collect", "name", "counter", "main"]}
# Languages whose symbols tree-sitter extracts as the regex rules do (C++ and Swift take their symbols from cpp_symbols
# and swift_symbols whatever grammar is installed, see tests/test_cpp_scan.py and tests/test_swift_scan.py; Kotlin
# takes its symbols from the regex rules and only its function lengths from tree-sitter, see tests/test_jvm_sizes.py;
# so do Rust, PHP and C#, whose symbols come from rust_symbols, php_symbols and csharp_symbols, see
# tests/test_rust_symbols.py, tests/test_php_symbols.py and tests/test_csharp_symbols.py)
TREE_SITTER_LANGUAGES = ["go", "java"]
