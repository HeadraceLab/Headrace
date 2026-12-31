"""
Unit tests for multi-language parsing and auxiliary routines in ProjectScanner.
"""

import pytest
from headrace.scanner import ProjectScanner


class TestProjectScannerLanguages:
    @pytest.fixture
    def scanner(self, tmp_path):
        return ProjectScanner(tmp_path, gitignore=None)

    def test_parse_python(self, scanner):
        code = """
import os
from sys import argv, exit
class AlphaModel:
    pass
def sync_runner():
    pass
async def async_fetch():
    pass
"""
        funcs, classes, imports = scanner._parse_python(code)
        assert "sync_runner" in funcs
        assert "async_fetch" in funcs
        assert "AlphaModel" in classes
        assert "os" in imports
        assert "sys" in imports

    def test_parse_js_ts(self, scanner):
        code = """
import React from 'react';
const lodash = require('lodash');
class ComponentCard {}
function renderPage() {}
const calculateTotal = () => {};
const handler = function() {};
"""
        funcs, classes, imports = scanner._parse_js_ts(code)
        assert "renderPage" in funcs
        assert "calculateTotal" in funcs
        assert "handler" in funcs
        assert "ComponentCard" in classes
        assert "react" in imports
        assert "lodash" in imports

    def test_parse_rust(self, scanner):
        code = """
use std::collections::HashMap;
use crate::engine::scheduler;

pub struct TaskQueue {
    size: usize,
}

pub enum AnomalyRegime {
    Normal,
    Critical,
}

pub fn calculate_phi() -> f64 {
    1.0
}

fn internal_metric() -> i32 {
    42
}
"""
        funcs, classes, imports = scanner._parse_rust(code)
        assert "calculate_phi" in funcs
        assert "internal_metric" in funcs
        assert "TaskQueue" in classes
        assert "AnomalyRegime" in classes
        assert "std::collections::HashMap" in imports  # Rust imports keep :: (rust_symbols)

    def test_parse_go(self, scanner):
        code = """
package main

import "fmt"
import (
    "net/http"
    "os"
)

type ArchGuard struct {
    Path string
}

type GateKeeper interface {
    Check() bool
}

func (g *ArchGuard) RunCheck() error {
    return nil
}

func StandaloneProcess() {
}
"""
        funcs, classes, imports = scanner._parse_go(code)
        assert "RunCheck" in funcs
        assert "StandaloneProcess" in funcs
        assert "ArchGuard" in classes
        assert "GateKeeper" in classes
        assert "fmt" in imports
        assert "net/http" in imports
        assert "os" in imports

    def test_parse_java(self, scanner):
        code = """
package com.example.guard;

import java.util.List;
import java.util.Map;

public class ArchitectureManager {
    private String projectId;

    public void executeAudit() {
    }

    protected boolean isCompliant() {
        return true;
    }
}

interface Auditor {
}
"""
        funcs, classes, imports = scanner._parse_java(code)
        assert "executeAudit" in funcs
        assert "isCompliant" in funcs
        assert "ArchitectureManager" in classes
        assert "Auditor" in classes
        assert "java.util.List" in imports
        assert "java.util.Map" in imports

    def test_parse_swift(self, scanner):
        code = """
import Foundation
import CoreData

public protocol MetricReporter {
}

open class HealthDashboard {
    public func updateView() {}
    static func buildGraph() {}
}
"""
        funcs, classes, imports = scanner._parse_swift(code)
        assert "updateView" in funcs
        assert "buildGraph" in funcs
        assert "HealthDashboard" in classes
        assert "MetricReporter" in classes
        assert "Foundation" in imports

    def test_parse_kotlin(self, scanner):
        code = """
package org.example

import kotlin.math.sqrt
import kotlinx.coroutines.flow

data class AnomalyRecord(val score: Double)

interface InspectionListener

class Pipeline {
    suspend fun processEvents() {}
}
"""
        funcs, classes, imports = scanner._parse_kotlin(code)
        assert "processEvents" in funcs
        assert "AnomalyRecord" in classes
        assert "InspectionListener" in classes
        assert "Pipeline" in classes
        assert "kotlin.math.sqrt" in imports

    def test_parse_csharp(self, scanner):
        code = """
using System;
using System.Collections.Generic;

namespace Example.Governor
{
    public interface IRuleValidator
    {
    }

    public class RuleEngine : IRuleValidator
    {
        public void EvaluateRule()
        {
        }

        private int CalculateDeviation()
        {
            return 0;
        }
    }
}
"""
        funcs, classes, imports = scanner._parse_csharp(code)
        assert "EvaluateRule" in funcs
        assert "CalculateDeviation" in funcs
        assert "IRuleValidator" in classes
        assert "RuleEngine" in classes
        assert "System" in imports

    def test_parse_cpp(self, scanner):
        code = """
#include <iostream>
#include "example.hpp"

class RateEstimator {
public:
    void fitProcess();
    double computeLogLikelihood();
};
"""
        funcs, classes, imports = scanner._parse_cpp(code)
        assert "RateEstimator" in classes
        assert "fitProcess" in funcs
        assert "computeLogLikelihood" in funcs
        assert any("iostream" in imp for imp in imports)
        assert any("example.hpp" in imp for imp in imports)

    def test_parse_php(self, scanner):
        code = """
<?php
namespace Example;

use App\\Services\\MetricService;

interface SecurityChecker {}

class PolicyInspector {
    public function inspectCommit() {}
}
"""
        funcs, classes, imports = scanner._parse_php(code)
        assert "PolicyInspector" in classes
        assert "SecurityChecker" in classes
        assert "inspectCommit" in funcs
        assert "App\\Services\\MetricService" in imports

    def test_parse_by_language_dispatch(self, tmp_path):
        scanner = ProjectScanner(tmp_path, language="rust", gitignore=None)
        funcs, classes, imports = scanner._parse_by_language("pub fn hello() {}")
        assert "hello" in funcs

        scanner_unknown = ProjectScanner(tmp_path, language="unsupported_lang", gitignore=None)
        assert scanner_unknown._parse_by_language("abc") == ([], [], [])

    def test_get_function_body(self, tmp_path):
        py_file = tmp_path / "sample.py"
        py_file.write_text(
            "def calculate(a, b):\n    return a + b\n\ndef helper():\n    return 0\n",
            encoding="utf-8"
        )
        scanner = ProjectScanner(tmp_path, gitignore=None)
        body = scanner.get_function_body(py_file, "calculate")
        assert "return a + b" in body
        assert scanner.get_function_body(py_file, "non_existent") == ""
        assert scanner.get_function_body(tmp_path / "missing.py", "calculate") == ""

    def test_find_similar_functions(self, tmp_path):
        f = tmp_path / "demo.py"
        f.write_text("def test_one(): pass\ndef test_two(): pass\ndef other_thing(): pass\n", encoding="utf-8")
        scanner = ProjectScanner(tmp_path, gitignore=None)
        scanner.scan()

        similar = scanner.find_similar_functions("test_one", threshold=0.6)
        assert len(similar) >= 1
        assert similar[0]["name"] == "test_two"
        assert similar[0]["similarity"] >= 0.6

    def test_scan_multi_language_project(self, tmp_path):
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "main.rs").write_text("pub fn main() {}", encoding="utf-8")
        (tmp_path / "src" / "lib.rs").write_text("pub struct LibModule;", encoding="utf-8")

        scanner = ProjectScanner(tmp_path, language="rust", gitignore=None)
        scanner._use_tree_sitter = False  # force regex fallback path
        result = scanner.scan()

        assert len(result["files"]) == 2
        assert "main" in result["functions"]
        assert "LibModule" in result["classes"]
