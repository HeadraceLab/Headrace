"""A small project per language whose one subject file would earn a finding of every check (the language list's
demand "every check either runs or says in the result why not", tests/test_conformance_languages.py).

Each sample: the files of the project, the subject file (the one checked), and the layer globs of the views layer (the
subject's) and the repositories layer (the file it imports), which the rules of RULES forbid. The subject holds, in
the words of each language: a class and a function named against the language's default styles; an import of the
repositories layer; a function longer than RULES' limit; a class with more methods than RULES' limit; a function
whose name and body a second file of the views layer repeats; the custom pattern's marker; an unused import; more
lines than RULES' file limit; no test file. The R sample adds what the four checks of the r section look for."""

# The rules every sample is checked with: small limits, every switch on, a custom pattern on every language
RULES = """language: {language}
layers:
  - name: views
    pattern: "{views}"
    forbidden_dependencies: [repositories]
  - name: repositories
    pattern: "{repositories}"
size:
  max_file_lines: 25
  max_function_lines: 4
  max_class_methods: 2
duplication:
  enabled: true
  content:
    min_lines: 4
    min_tokens: 20
test_presence:
  enabled: true
unused_imports:
  enabled: true
forbidden_patterns:
  custom:
    - id: marker
      regex: FORBIDDEN_MARKER
"""


def _padded(text: str, comment: str) -> str:
    """text with comment lines appended, so that it is longer than RULES' file limit"""
    return text + "".join(f"{comment} line {number}\n" for number in range(12))


PYTHON_HELPER = '''def shared_helper(items):
    total = 0
    for item in items:
        total = total + item * 2
    return total
'''
PYTHON_SUBJECT = '''import json
from app.repositories.store import load



class bad_class:
    def first(self):
        return 1

    def second(self):
        return 2

    def third(self):
        return 3


def BadFunction():
    value = load()
    value = value + 1
    value = value + 2
    value = value + FORBIDDEN_MARKER
    return value


''' + PYTHON_HELPER
PYTHON_OTHER = PYTHON_HELPER

JS_HELPER = '''export function sharedHelper(items) {
  let total = 0;
  for (const item of items) {
    total = total + item * 2;
  }
  return total;
}
'''
JS_SUBJECT = '''import fs from "fs";
import { load } from "../repositories/store.js";

class bad_class {
  first() { return 1; }
  second() { return 2; }
  third() { return 3; }
}

export function Bad_function() {
  let value = load();
  value = value + 1;
  value = value + 2;
  value = value + FORBIDDEN_MARKER;
  return value;
}

''' + JS_HELPER
JS_OTHER = JS_HELPER

GO_HELPER = '''
func SharedHelper(items []int) int {
	total := 0
	for _, item := range items {
		total = total + item*2
	}
	return total
}
'''
GO_SUBJECT = '''package views

import (
	"fmt"

	"example.com/app/src/repositories"
)

type bad_type struct{}

func (b bad_type) First() int  { return 1 }
func (b bad_type) Second() int { return 2 }
func (b bad_type) Third() int  { return 3 }

func Bad_function() int {
	value := repositories.Load()
	value = value + 1
	value = value + 2
	value = value + FORBIDDEN_MARKER
	return value
}
''' + GO_HELPER
GO_OTHER = '''package more
''' + GO_HELPER

JAVA_HELPER = '''    public static int sharedHelper(int[] items) {
        int total = 0;
        for (int item : items) {
            total = total + item * 2;
        }
        return total;
    }
}
'''
JAVA_SUBJECT = '''package com.acme.views;

import java.util.List;
import com.acme.repositories.Store;

public class bad_class {
    public int first() { return 1; }
    public int second() { return 2; }
    public int third() { return 3; }

    public int Bad_function() {
        int value = Store.load();
        value = value + 1;
        value = value + 2;
        value = value + FORBIDDEN_MARKER;
        return value;
    }

''' + JAVA_HELPER
JAVA_OTHER = '''package com.acme.views.more;

public class bad_class {
''' + JAVA_HELPER

KOTLIN_HELPER = '''
fun sharedHelper(items: List<Int>): Int {
    var total = 0
    for (item in items) {
        total = total + item * 2
    }
    return total
}
'''
KOTLIN_SUBJECT = '''package com.acme.views

import java.io.File
import com.acme.repositories.load

class bad_class {
    fun first(): Int = 1
    fun second(): Int = 2
    fun third(): Int = 3
}

fun Bad_function(): Int {
    var value = load()
    value = value + 1
    value = value + 2
    value = value + FORBIDDEN_MARKER
    return value
}
''' + KOTLIN_HELPER
KOTLIN_OTHER = '''package com.acme.views.more
''' + KOTLIN_HELPER

RUST_HELPER = '''pub fn shared_helper(items: &[i32]) -> i32 {
    let mut total = 0;
    for item in items {
        total = total + item * 2;
    }
    total
}
'''
RUST_SUBJECT = '''use std::collections::HashMap;
use crate::repositories::store::load;

pub struct bad_struct;

impl bad_struct {
    pub fn first(&self) -> i32 { 1 }
    pub fn second(&self) -> i32 { 2 }
    pub fn third(&self) -> i32 { 3 }
}

pub fn BadFunction() -> i32 {
    let mut value = load();
    value = value + 1;
    value = value + 2;
    value = value + FORBIDDEN_MARKER;
    value
}

''' + RUST_HELPER
RUST_OTHER = RUST_HELPER

PHP_HELPER = '''
function sharedHelper($items)
{
    $total = 0;
    foreach ($items as $item) {
        $total = $total + $item * 2;
    }
    return $total;
}
'''
PHP_SUBJECT = '''<?php
namespace App\\Views;

use App\\Repositories\\Store;
use App\\Unused\\Thing;

class bad_class
{
    public function first() { return 1; }
    public function second() { return 2; }
    public function third() { return 3; }

    public function Bad_function()
    {
        $value = Store::load();
        $value = $value + 1;
        $value = $value + 2;
        $value = $value + FORBIDDEN_MARKER;
        return $value;
    }
}
''' + PHP_HELPER
PHP_OTHER = '''<?php
namespace App\\Views;
''' + PHP_HELPER

CSHARP_HELPER = '''    public static int SharedHelper(int[] items)
    {
        int total = 0;
        foreach (var item in items)
        {
            total = total + item * 2;
        }
        return total;
    }
}
'''
CSHARP_SUBJECT = '''using System.Text;
using App.Repositories;

namespace App.Views;

public class bad_class
{
    public int First() { return 1; }
    public int Second() { return 2; }
    public int Third() { return 3; }

    public int bad_function()
    {
        int value = Store.Load();
        value = value + 1;
        value = value + 2;
        value = value + FORBIDDEN_MARKER;
        return value;
    }

''' + CSHARP_HELPER
CSHARP_OTHER = '''namespace App.Views;

public static class bad_class
{
''' + CSHARP_HELPER

SWIFT_HELPER = '''
public func sharedHelper(_ items: [Int]) -> Int {
    var total = 0
    for item in items {
        total = total + item * 2
    }
    return total
}
'''
SWIFT_SUBJECT = '''import Foundation
import Repositories

public class bad_class {
    public func first() -> Int { return 1 }
    public func second() -> Int { return 2 }
    public func third() -> Int { return 3 }
}

public func Bad_function() -> Int {
    var value = load()
    value = value + 1
    value = value + 2
    value = value + FORBIDDEN_MARKER
    return value
}
''' + SWIFT_HELPER
SWIFT_OTHER = '''public enum bad_class {}
''' + SWIFT_HELPER

CPP_HELPER = '''
int shared_helper(const std::vector<int>& items) {
    int total = 0;
    for (int item : items) {
        total = total + item * 2;
    }
    return total;
}
'''
CPP_SUBJECT = '''#include <vector>
#include "../repositories/store.h"

class bad_class {
public:
    int first() { return 1; }
    int second() { return 2; }
    int third() { return 3; }
};

int BAD_function() {
    int value = load();
    value = value + 1;
    value = value + 2;
    value = value + FORBIDDEN_MARKER;
    return value;
}
''' + CPP_HELPER
CPP_OTHER = '''#include <vector>
''' + CPP_HELPER

R_HELPER = '''shared_helper <- function(items) {
  total <- 0
  for (item in items) {
    total <- total + item * 2
  }
  total
}
'''
R_SUBJECT = '''library(jsonlite)
source("R/repositories/store.R")

BadClass <- R6::R6Class("bad_class", public = list(
  first = function() 1,
  second = function() 2,
  third = function() 3
))

BadFunction <- function() {
  value <- load_store()
  value <- value + 1
  value <- value + 2
  value <- value + FORBIDDEN_MARKER
  value
}

''' + R_HELPER
R_OTHER = R_HELPER

SWIFT_MANIFEST = ('// swift-tools-version:5.9\nimport PackageDescription\n\nlet package = Package(\n    name: "App",\n'
                  '    targets: [\n        .target(name: "Repositories"),\n'
                  '        .target(name: "Views", dependencies: ["Repositories"]),\n    ]\n)\n')


def _sample(subject: str, views: str, repositories: str, files: dict) -> dict:
    return {"subject": subject, "views": views, "repositories": repositories, "files": files}


SAMPLES = {
    "python": _sample("src/app/views/bad_view.py", "src/app/views/**", "src/app/repositories/**", {
        "pyproject.toml": "[project]\nname = 'app'\n", "src/app/__init__.py": "",
        "src/app/views/__init__.py": "", "src/app/repositories/__init__.py": "",
        "src/app/views/bad_view.py": _padded(PYTHON_SUBJECT, "#"),
        "src/app/views/other_view.py": PYTHON_OTHER,
        "src/app/repositories/store.py": "def load():\n    return 1\n"}),
    "javascript": _sample("src/views/badView.js", "src/views/**", "src/repositories/**", {
        "package.json": '{"name": "app", "type": "module"}\n',
        "src/views/badView.js": _padded(JS_SUBJECT, "//"), "src/views/otherView.js": JS_OTHER,
        "src/repositories/store.js": "export function load() { return 1; }\n"}),
    "typescript": _sample("src/views/badView.ts", "src/views/**", "src/repositories/**", {
        "package.json": '{"name": "app", "type": "module"}\n', "tsconfig.json": "{}\n",
        "src/views/badView.ts": _padded(JS_SUBJECT.replace("store.js", "store"), "//"),
        "src/views/otherView.ts": JS_OTHER,
        "src/repositories/store.ts": "export function load(): number { return 1; }\n"}),
    "go": _sample("src/views/bad_view.go", "src/views/**", "src/repositories/**", {
        "go.mod": "module example.com/app\n\ngo 1.21\n",
        "src/views/bad_view.go": _padded(GO_SUBJECT, "//"), "src/views/more/other_view.go": GO_OTHER,
        "src/repositories/store.go": "package repositories\n\nfunc Load() int { return 1 }\n"}),
    "java": _sample("src/main/java/com/acme/views/BadView.java", "src/main/java/com/acme/views/**",
                    "src/main/java/com/acme/repositories/**", {
        "pom.xml": "<project><modelVersion>4.0.0</modelVersion></project>\n",
        "src/main/java/com/acme/views/BadView.java": _padded(JAVA_SUBJECT, "//"),
        "src/main/java/com/acme/views/more/OtherView.java": JAVA_OTHER,
        "src/main/java/com/acme/repositories/Store.java":
            "package com.acme.repositories;\n\npublic class Store {\n    public static int load() { return 1; }\n}\n"}),
    "kotlin": _sample("src/main/kotlin/com/acme/views/BadView.kt", "src/main/kotlin/com/acme/views/**",
                      "src/main/kotlin/com/acme/repositories/**", {
        "build.gradle.kts": 'plugins {\n    kotlin("jvm")\n}\n',
        "src/main/kotlin/com/acme/views/BadView.kt": _padded(KOTLIN_SUBJECT, "//"),
        "src/main/kotlin/com/acme/views/more/OtherView.kt": KOTLIN_OTHER,
        "src/main/kotlin/com/acme/repositories/Store.kt": "package com.acme.repositories\n\nfun load(): Int = 1\n"}),
    "rust": _sample("src/views/bad_view.rs", "src/views/**", "src/repositories/**", {
        "Cargo.toml": '[package]\nname = "app"\nversion = "0.1.0"\nedition = "2021"\n',
        "src/lib.rs": "pub mod views;\npub mod repositories;\n",
        "src/views/mod.rs": "pub mod bad_view;\npub mod other_view;\n",
        "src/repositories/mod.rs": "pub mod store;\n",
        "src/views/bad_view.rs": _padded(RUST_SUBJECT, "//"), "src/views/other_view.rs": RUST_OTHER,
        "src/repositories/store.rs": "pub fn load() -> i32 { 1 }\n"}),
    "php": _sample("src/Views/BadView.php", "src/Views/**", "src/Repositories/**", {
        "composer.json": '{"name": "acme/app", "autoload": {"psr-4": {"App\\\\": "src/"}}}\n',
        "src/Views/BadView.php": _padded(PHP_SUBJECT, "//"), "src/Views/OtherView.php": PHP_OTHER,
        "src/Repositories/Store.php": "<?php\nnamespace App\\Repositories;\n\nclass Store\n{\n"
                                      "    public static function load() { return 1; }\n}\n"}),
    "csharp": _sample("src/Views/BadView.cs", "src/Views/**", "src/Repositories/**", {
        "App.csproj": '<Project Sdk="Microsoft.NET.Sdk">\n</Project>\n',
        "src/Views/BadView.cs": _padded(CSHARP_SUBJECT, "//"), "src/Views/OtherView.cs": CSHARP_OTHER,
        "src/Repositories/Store.cs": "namespace App.Repositories;\n\npublic static class Store\n{\n"
                                     "    public static int Load() { return 1; }\n}\n"}),
    "swift": _sample("Sources/Views/BadView.swift", "Sources/Views/**", "Sources/Repositories/**", {
        "Package.swift": SWIFT_MANIFEST,
        "Sources/Views/BadView.swift": _padded(SWIFT_SUBJECT, "//"), "Sources/Views/OtherView.swift": SWIFT_OTHER,
        "Sources/Repositories/Store.swift": "public func load() -> Int { return 1 }\n"}),
    "cpp": _sample("src/views/bad_view.cpp", "src/views/**", "src/repositories/**", {
        "CMakeLists.txt": "cmake_minimum_required(VERSION 3.20)\nproject(app CXX)\n",
        "src/views/bad_view.cpp": _padded(CPP_SUBJECT, "//"), "src/views/other_view.cpp": CPP_OTHER,
        "src/repositories/store.h": "#pragma once\nint load();\n",
        "src/repositories/store.cpp": '#include "store.h"\nint load() { return 1; }\n'}),
    "r": _sample("R/views/bad_view.R", "R/views/**", "R/repositories/**", {
        "DESCRIPTION": "Package: app\nVersion: 0.1.0\n",
        "R/views/bad_view.R": _padded(R_SUBJECT, "#"), "R/views/other_view.R": R_OTHER,
        "R/repositories/store.R": "load_store <- function() 1\n"}),
}


# The shape of AZL-31: one line opening a block comment (an R string) that never closes, put right before the
# subject's long function, so that every reader loses what follows; every check that finds less must say so
# (tests/test_conformance_languages.py)
UNCLOSED_LINE = "/* the rest is unreadable"
UNCLOSED_R_LINE = '"the rest is unreadable'


def unclosed_sample(language: str) -> dict:
    """The files of the language's sample with UNCLOSED_LINE (R: UNCLOSED_R_LINE) in its subject (not Python: its parser reports a
    parse_error)"""
    sample = SAMPLES[language]
    lines = sample["files"][sample["subject"]].split("\n")
    at = next(index for index, line in enumerate(lines)
              if any(name in line for name in ("Bad_function", "BadFunction", "BAD_function", "bad_function")))
    line = UNCLOSED_R_LINE if language == "r" else UNCLOSED_LINE
    return {**sample["files"], sample["subject"]: "\n".join(lines[:at] + [line] + lines[at:])}
