import json
import sys
from pathlib import Path

import pytest

from tests.conftest import RecordingContext, load_plugin_package

plugin = load_plugin_package()
library = sys.modules["pmprompt_plugin.library"]
tools = sys.modules["pmprompt_plugin.tools"]

UPSTREAM_SKILL_COUNT = 39


def test_bundles_all_39_upstream_skills():
    names = {s.name for s in library.load_index()}
    assert len(names) == UPSTREAM_SKILL_COUNT
    for expected in ("prd-writer", "shape-up", "opportunity-solution-trees", "pm-navigator"):
        assert expected in names


def test_every_skill_has_description_and_known_category():
    categorized = {n for names in library.CATEGORIES.values() for n in names}
    for skill in library.load_index():
        assert skill.description, skill.name
        assert skill.category != "other", f"{skill.name} is not in any category"
        assert skill.name in categorized


def test_categories_only_name_bundled_skills():
    bundled = {s.name for s in library.load_index()}
    for cat, names in library.CATEGORIES.items():
        missing = set(names) - bundled
        assert not missing, f"{cat} names missing skills: {missing}"


def test_register_registers_skills_tools_and_command():
    ctx = RecordingContext()
    plugin.register(ctx)
    assert len(ctx.skills) == UPSTREAM_SKILL_COUNT
    assert set(ctx.tools) == {"pmprompt_list_skills", "pmprompt_search_skills", "pmprompt_get_skill"}
    assert "pmprompt" in ctx.commands


def test_list_tool_groups_by_category():
    out = json.loads(tools.list_skills({}))
    assert out["count"] == UPSTREAM_SKILL_COUNT
    assert "requirements" in out["categories"]
    names = [s["name"] for s in out["categories"]["requirements"]]
    assert "prd-writer" in names


def test_list_tool_filters_and_rejects_unknown_category():
    out = json.loads(tools.list_skills({"category": "planning"}))
    assert out["count"] == len(library.CATEGORIES["planning"])
    bad = json.loads(tools.list_skills({"category": "nope"}))
    assert "error" in bad and "planning" in bad["categories"]


@pytest.mark.parametrize("query,expected", [
    ("write a PRD for saved searches", "prd-writer"),
    ("prioritize features with RICE", "feature-prioritization-assistant"),
    ("plan a shape up cycle with an appetite", "shape-up"),
    ("build an opportunity solution tree", "opportunity-solution-trees"),
    ("synthesize customer interview feedback into themes", "user-feedback-synthesizer"),
    ("set OKRs for next quarter", "okrs"),
    ("split requirements into user stories", "user-stories"),
])
def test_search_ranks_expected_skill_first(query, expected):
    out = json.loads(tools.search_skills({"query": query}))
    assert out["matches"], query
    assert out["matches"][0]["name"] == expected, [m["name"] for m in out["matches"]]
    assert out["matches"][0]["skill"] == f"pmprompt:{expected}"


def test_search_requires_query_and_handles_no_match():
    assert "error" in json.loads(tools.search_skills({}))
    out = json.loads(tools.search_skills({"query": "zzqxv"}))
    assert out["matches"] == []


def test_get_skill_returns_instructions_and_reference():
    out = json.loads(tools.get_skill({"name": "pmprompt:prd-writer"}))
    assert out["file"] == "SKILL.md"
    assert "# Write a PRD" in out["content"]
    ref = json.loads(tools.get_skill({"name": "prd-writer", "reference": "template.md"}))
    assert ref["file"] == "references/template.md"
    assert ref["content"].strip()


@pytest.mark.parametrize("bad", ["../../plugin.yaml", "../SKILL.md", "/etc/passwd", "nope.md"])
def test_get_skill_refuses_references_outside_the_skill(bad):
    out = json.loads(tools.get_skill({"name": "prd-writer", "reference": bad}))
    assert "error" in out
    assert "content" not in out


@pytest.mark.parametrize("bad", ["../prd-writer", "pmprompt:../../x", "", "does-not-exist"])
def test_get_skill_unknown_or_unsafe_names(bad):
    out = json.loads(tools.get_skill({"name": bad}))
    assert "error" in out


def test_slash_command_lists_and_searches():
    listing = tools.command_pmprompt("")
    assert "pmprompt:prd-writer" in listing
    assert "[planning]" in listing
    found = tools.command_pmprompt("shape up")
    assert "pmprompt:shape-up" in found
    assert "Categories:" in tools.command_pmprompt("help")


def test_plugin_code_makes_no_network_or_process_calls(plugin_root: Path):
    import ast

    banned_modules = {"socket", "urllib", "http", "requests", "httpx", "subprocess", "aiohttp"}
    for py in ("__init__.py", "library.py", "tools.py"):
        tree = ast.parse((plugin_root / py).read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                mods = {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                mods = {(node.module or "").split(".")[0]}
            else:
                continue
            assert not mods & banned_modules, f"{py} imports {mods & banned_modules}"
