"""
Unit tests for TeamCollaboration rule versioning and conflict resolution.
"""

import pytest

from headrace.team import TeamCollaboration


class TestTeamCollaboration:
    @pytest.fixture
    def team(self, tmp_path):
        return TeamCollaboration(project_path=str(tmp_path))

    def test_create_rule_and_duplicate(self, team):
        content = {"naming": {"functions": "snake_case"}}
        assert team.create_rule("core_convention", "Core rules", content, author="alice", tags=["backend"]) is True
        assert team.create_rule("core_convention", "Dup", content, author="bob") is False

        rule = team.get_rule("core_convention")
        assert rule is not None
        assert rule["current_version"] == "1.0.0"
        assert rule["authors"] == ["alice"]
        assert "backend" in rule["tags"]
        assert rule["versions_count"] == 1

    def test_update_rule_version_bump(self, team):
        team.create_rule("naming_rule", "Desc", {"key": 1}, author="alice")
        assert team.update_rule("naming_rule", {"key": 2}, author="bob", description="bump value") is True

        rule = team.get_rule("naming_rule")
        assert rule["current_version"] == "1.0.1"
        assert "bob" in rule["authors"]
        assert rule["versions_count"] == 2
        assert rule["content"]["key"] == 2

        # Non-existent rule update
        assert team.update_rule("unknown_rule", {}, author="bob") is False

    def test_list_rules_with_tags(self, team):
        team.create_rule("rule_fe", "FE", {}, author="carol", tags=["frontend"])
        team.create_rule("rule_be", "BE", {}, author="dave", tags=["backend"])

        all_rules = team.list_rules()
        assert len(all_rules) == 2

        fe_only = team.list_rules(tag="frontend")
        assert len(fe_only) == 1
        assert fe_only[0]["name"] == "rule_fe"

    def test_history_logging(self, team):
        team.create_rule("hist_rule", "Desc", {"x": 10}, author="alice")
        team.update_rule("hist_rule", {"x": 20}, author="bob")

        history = team.get_history()
        assert len(history) >= 2
        assert history[-1]["action"] == "update"
        assert history[-1]["author"] == "bob"

        filtered_hist = team.get_history(rule_name="hist_rule")
        assert all(h["rule"] == "hist_rule" for h in filtered_hist)

    def test_conflict_resolution_strategies(self, team):
        team.create_rule("shared_rule", "Desc", {"a": 1, "b": 1}, author="alice")
        team.update_rule("shared_rule", {"a": 2, "b": 1}, author="bob")  # 1.0.1

        # Test accept1
        assert team.resolve_conflict("shared_rule", "1.0.0", "1.0.1", resolution="accept1", author="charlie") is True
        assert team.get_rule("shared_rule")["content"]["a"] == 1
        assert team.get_rule("shared_rule")["current_version"] == "1.0.2"

        # Test accept2
        assert team.resolve_conflict("shared_rule", "1.0.0", "1.0.1", resolution="accept2", author="charlie") is True
        assert team.get_rule("shared_rule")["content"]["a"] == 2
        assert team.get_rule("shared_rule")["current_version"] == "1.0.3"

        # Test merge
        team.update_rule("shared_rule", {"c": 3}, author="dave")
        assert team.resolve_conflict("shared_rule", "1.0.0", "1.0.4", resolution="merge", author="charlie") is True
        merged = team.get_rule("shared_rule")["content"]
        assert "a" in merged and "c" in merged

        # Invalid resolution
        assert team.resolve_conflict("shared_rule", "1.0.0", "1.0.1", resolution="invalid_mode", author="charlie") is False
        assert team.resolve_conflict("shared_rule", "missing_v1", "1.0.1", resolution="merge", author="charlie") is False
        assert team.resolve_conflict("missing_rule", "1.0.0", "1.0.1", resolution="merge", author="charlie") is False

    def test_export_and_import_rules(self, team, tmp_path):
        team.create_rule("export_rule", "Desc", {"setting": True}, author="eve", tags=["export"])
        export_file = tmp_path / "team_rules_export.json"

        assert team.export_rules(str(export_file)) is True
        assert export_file.exists()

        # Import into fresh team instance
        new_team_dir = tmp_path / "new_project"
        new_team_dir.mkdir()
        new_team = TeamCollaboration(project_path=str(new_team_dir))

        assert new_team.import_rules(str(export_file), author="importer") is True
        imported_rule = new_team.get_rule("export_rule")
        assert imported_rule is not None
        assert imported_rule["content"]["setting"] is True
        assert imported_rule["authors"] == ["importer"]
