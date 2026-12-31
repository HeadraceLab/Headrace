"""
Rule templates tables - the rule templates live below config, so that nothing below config imports rule_ui (whose
exporters ask ConfigManager: core_second_opinion_exports)

The rule templates (RuleUI.TEMPLATES, the same list) and the functions that read nothing but them, moved out of rule_ui
(design K1, row C06-4; the lead's ruling of 2026-12-21: the template tables move below config, then the exporters ask
the loader), so that config's inference (config_infer, config_infer_families) reads them without importing rule_ui. No
behaviour changes with the move; rule_ui re-exports every name.
"""

import copy
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

from .language_checks import CLASS_WALK_WORDS
from .rule_templates_frameworks import FRAMEWORK_TEMPLATE_CANDIDATES, FRAMEWORK_TEMPLATE_CONFIGS
from .rule_templates_r import R_TEMPLATE_CONFIGS

# What a preset's description adds: its shared limit of methods per class switches that check on for the seven
# languages beyond Python ("set means written"; the designer's reading 3 of 2026-12-05: "The preset's description says
# so")
_SWITCHES_CLASSES_ON = f"; its limit of methods per class also switches that check on for {CLASS_WALK_WORDS}"


@dataclass
class RuleTemplate:
    """Rule template"""
    name: str
    description: str
    category: str
    config: Dict
    is_default: bool = False
    # A language whose default naming (NamingChecker.default_naming) is the template's naming section, read when the
    # template is used, so it is always the one headrace init and generate_rules write
    naming_language: Optional[str] = None
    # The candidates of the template (rule_templates_frameworks.TemplateCandidate), which init proposes where measured
    candidates: Tuple = ()


# The R structure templates (rule_templates_r): framework templates of a chosen project structure
R_FRAMEWORK_TEMPLATES = tuple(RuleTemplate(name=name, description=description, category="framework", config=config)
                              for name, description, config in R_TEMPLATE_CONFIGS)
# The framework layout templates (rule_templates_frameworks): the layers of a common framework's project layout
LAYOUT_FRAMEWORK_TEMPLATES = tuple(RuleTemplate(name=name, description=description, category="framework",
                                                config=config, candidates=FRAMEWORK_TEMPLATE_CANDIDATES.get(name, ()))
                                   for name, description, config in FRAMEWORK_TEMPLATE_CONFIGS)

# Predefined rule templates (RuleUI.TEMPLATES is this list). The two presets hold their three limits and no naming
# style (the designer's answer 4.5 of 2026-11-29: the styles they held were Python's and replaced another language's
# own), so no entry point writes one from them: init --template, generate_rules, apply_template, reset_config (see
# _language_naming)
TEMPLATES = [
    RuleTemplate(
        name="strict",
        description="strict mode - all checks enabled" + _SWITCHES_CLASSES_ON,
        category="preset",
        config={
            "size": {
                "max_file_lines": 300,
                "max_function_lines": 30,
                "max_class_methods": 15,
            },
        },
        is_default=True,
    ),
    RuleTemplate(
        name="relaxed",
        description="relaxed mode - relaxes the size limits for files, functions, and classes" + _SWITCHES_CLASSES_ON,
        category="preset",
        config={
            "size": {
                "max_file_lines": 1500,
                "max_function_lines": 100,
                "max_class_methods": 50,
            },
        },
    ),
    RuleTemplate(
        name="python_standard",
        description="Python standard - follows PEP 8",
        category="language",
        config={
            "naming": {
                "functions": "snake_case",
                "classes": "PascalCase",
                "constants": "UPPER_SNAKE_CASE",
            },
        },
    ),
    RuleTemplate(
        name="javascript_standard",
        description="JavaScript standard - follows the ESLint conventions",
        category="language",
        config={
            "naming": {
                "functions": "camelCase",
                "classes": "PascalCase",
                "constants": "UPPER_SNAKE_CASE",
            },
        },
    ),
    RuleTemplate(name="jvm_standard", category="language", config={}, naming_language="java",
                 description="Java and Kotlin standard - follows the Java and Kotlin coding conventions"),
    RuleTemplate(name="go_standard", category="language", config={}, naming_language="go",
                 description="Go standard - follows the Effective Go conventions"),
    RuleTemplate(name="rust_standard", category="language", config={}, naming_language="rust",
                 description="Rust standard - follows the rustc lint conventions"),
    RuleTemplate(name="php_standard", category="language", config={}, naming_language="php",
                 description="PHP standard - follows PSR-1 and PSR-12"),
    RuleTemplate(name="csharp_standard", category="language", config={}, naming_language="csharp",
                 description="C# standard - follows the .NET naming guidelines"),
    RuleTemplate(name="swift_standard", category="language", config={}, naming_language="swift",
                 description="Swift standard - follows the Swift API Design Guidelines"),
    RuleTemplate(name="cpp_standard", category="language", config={}, naming_language="cpp",
                 description="C++ standard - PascalCase types, camelCase or snake_case functions, kPascalCase, "
                             "UPPER_SNAKE_CASE or PascalCase constants, UPPER_SNAKE_CASE macros"),
    RuleTemplate(name="r_standard", category="language", config={}, naming_language="r",
                 description="R standard - follows the tidyverse style guide"),
    *R_FRAMEWORK_TEMPLATES,
    *LAYOUT_FRAMEWORK_TEMPLATES,
]


def template_family(name: Optional[str]) -> Optional[str]:
    """The family of a language's standard template (category language: python_standard, javascript_standard,
    jvm_standard, go_standard, ...), None for every other template (presets, framework templates) and no template: the
    family whose standard template the table of languages names it"""
    from .language_table import TEMPLATE_FAMILIES
    found = next((item for item in TEMPLATES if item.name == name), None)
    if found is None or found.category != "language":
        return None
    return TEMPLATE_FAMILIES[found.name]


def registry_template_body(template: str) -> Dict:
    """A language's standard template's rules as a family's rules hold them (S0 B-19, the designer's reply 6, group 4):
    its configuration with the registry's naming in full (NamingChecker.default_naming of the first language whose row
    names the template, files included), since choosing a template is a deliberate pin; the template's own naming keys
    first, in its order, then the registry's others. The shared file keeps what it took before (rule 1)"""
    from .checkers.naming import NamingChecker
    from .language_table import ROWS
    body = copy.deepcopy(next(item for item in TEMPLATES if item.name == template).config)
    registry = NamingChecker.default_naming(next(row.name for row in ROWS if row.template == template))
    body["naming"] = {**{key: registry[key] for key in body.get("naming", {}) if key in registry}, **registry}
    return body
