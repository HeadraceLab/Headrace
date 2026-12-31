"""The candidates of a template (stream init-candidates, milestone 1; design-init-proposals.md, section 3 on templates
and ruling 5; its refresh of 2026-11-29, 1.2 and L10; the lead's ruling C1 of 2026-11-30): RuleTemplate.candidates,
empty by default; django and laravel hold their candidates, each an exemptions entry with checks [test_presence] and the
reason "no test file expected (<template>)", and no number; no other template holds one."""
from headrace.rule_ui import RuleTemplate, RuleUI

EXPECTED = {
    "django": [("**/migrations/**", "no test file expected (django)"), ("manage.py", "no test file expected (django)")],
    "laravel": [("database/**", "no test file expected (laravel)"),
                ("app/Providers/**", "no test file expected (laravel)")],
}


def _template(name):
    return next(item for item in RuleUI.TEMPLATES if item.name == name)


def test_a_template_has_no_candidates_by_default():
    """Mutant: the field missing or given a value by default"""
    assert RuleTemplate(name="x", description="", category="framework", config={}).candidates == ()


def test_django_and_laravel_hold_their_candidates_as_exemptions_from_test_presence():
    """Mutant: a glob, a reason or the checks of a candidate changed"""
    for name, expected in EXPECTED.items():
        candidates = _template(name).candidates
        assert [(item.pattern, item.reason) for item in candidates] == expected
        assert {item.key for item in candidates} == {"exemptions"}
        assert [item.entry() for item in candidates] == [
            {"pattern": pattern, "reason": reason, "checks": ["test_presence"]} for pattern, reason in expected]


def test_an_entry_is_an_object_of_its_own_each_time():
    """Mutant: the entry hands out the candidate's own list (a YAML anchor when written twice)"""
    candidate = _template("django").candidates[0]
    first, second = candidate.entry(), candidate.entry()
    assert first == second and first["checks"] is not second["checks"]


def test_every_candidate_names_test_presence_in_its_checks():
    """The lead's ruling on the review's note: no candidate without checks (so no sentence for one is needed). Mutant:
    a candidate without checks, or with another check"""
    for item in RuleUI.TEMPLATES:
        for candidate in item.candidates:
            assert candidate.values.get("checks") == ["test_presence"], (item.name, candidate)


def test_no_other_template_holds_a_candidate_and_no_candidate_holds_a_number():
    """Mutant: a candidate added to another template, or a number in one"""
    assert sorted(item.name for item in RuleUI.TEMPLATES if item.candidates) == ["django", "laravel"]
    for item in RuleUI.TEMPLATES:
        for candidate in item.candidates:
            assert not any(isinstance(value, (int, float)) for value in candidate.entry().values())
