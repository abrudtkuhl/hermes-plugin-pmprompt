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
    spaced = json.loads(tools.list_skills({"category": "launch and communication"}))
    underscored = json.loads(tools.list_skills({"category": "launch_and_communication"}))
    assert spaced["count"] == underscored["count"] == len(library.CATEGORIES["launch-and-communication"])
    bad = json.loads(tools.list_skills({"category": "nope"}))
    assert "error" in bad and "planning" in bad["categories"]


@pytest.mark.parametrize("query,expected", [
    ("write a PRD for saved searches", "prd-writer"),
    ("prioritize features", "feature-prioritization-assistant"),
    ("prioritize features with RICE", "feature-prioritization-assistant"),
    ("plan a shape up cycle with an appetite", "shape-up"),
    ("build an opportunity solution tree", "opportunity-solution-trees"),
    ("synthesize customer interview feedback into themes", "user-feedback-synthesizer"),
    ("synthesize customer interviews", "user-feedback-synthesizer"),
    ("goals", "okrs"),
    ("set OKRs for next quarter", "okrs"),
    ("split requirements into user stories", "user-stories"),
])
def test_search_ranks_expected_skill_first(query, expected):
    out = json.loads(tools.search_skills({"query": query}))
    assert out["matches"], query
    assert out["matches"][0]["name"] == expected, [m["name"] for m in out["matches"]]
    assert out["matches"][0]["skill"] == f"pmprompt:{expected}"


def test_search_handles_derived_words_and_phrase_bonus():
    strategy = [m["name"] for m in json.loads(tools.search_skills({"query": "product strategy"}))["matches"]]
    assert "strategic-narrative" in strategy
    pricing = [m["name"] for m in json.loads(tools.search_skills({"query": "pricing model"}))["matches"]]
    assert "monetizing-innovation" in pricing
    # "ok" must not get a substring bonus from "hooked-model"
    assert "hooked-model" not in [m["name"] for m in json.loads(tools.search_skills({"query": "ok"}))["matches"]]


def test_search_requires_query_and_handles_no_match():
    assert "error" in json.loads(tools.search_skills({}))
    out = json.loads(tools.search_skills({"query": "zzqxv"}))
    assert out["matches"] == []


@pytest.mark.parametrize("bad_limit", [0, -1, 21, "abc", "5", 5.5, True, []])
def test_search_rejects_invalid_limit(bad_limit):
    out = json.loads(tools.search_skills({"query": "write a prd", "limit": bad_limit}))
    assert "error" in out


def test_search_limit_schema_has_bounds():
    limit_schema = tools.SEARCH_SKILLS["parameters"]["properties"]["limit"]
    assert limit_schema["minimum"] == 1
    assert limit_schema["maximum"] == 20


def test_search_accepts_valid_limits_and_defaults():
    assert len(json.loads(tools.search_skills({"query": "write a prd", "limit": 20}))["matches"]) <= 20
    assert json.loads(tools.search_skills({"query": "write a prd", "limit": None}))["matches"]
    with pytest.raises(ValueError):
        library.search_skills("write a prd", 0)
    with pytest.raises(TypeError):
        library.search_skills("write a prd", "5")


def test_get_skill_returns_instructions_and_reference():
    out = json.loads(tools.get_skill({"name": "pmprompt:prd-writer"}))
    assert out["file"] == "SKILL.md"
    assert "# Write a PRD" in out["content"]
    ref = json.loads(tools.get_skill({"name": "prd-writer", "reference": "template.md"}))
    assert ref["file"] == "references/template.md"
    assert ref["content"].strip()


def test_get_skill_serves_connectors_doc():
    out = json.loads(tools.get_skill({"name": "prd-writer", "reference": "CONNECTORS.md"}))
    assert "error" not in out, out
    assert out["file"] == "CONNECTORS.md"
    assert "Connectors" in out["content"]
    assert "does not bundle" in out["content"]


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


def test_slash_command_accepts_underscore_and_quoted_categories():
    for raw in ("metrics_and_feedback", "metrics_and-feedback", '"planning"', "launch_and_communication"):
        out = tools.command_pmprompt(raw)
        assert out.startswith("PMPrompt skills ("), (raw, out[:80])
    assert "pmprompt:metrics-review" in tools.command_pmprompt("metrics_and_feedback")


def test_slash_command_never_raises(monkeypatch):
    def boom(*_args, **_kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(library, "list_skills", boom)
    out = tools.command_pmprompt("")
    assert out.startswith("PMPrompt error: boom")


def test_fallback_frontmatter_reads_scalar_fields():
    text = '---\nname: example\ndescription: "A quoted: value"\n---\n# body\n'
    assert library._fallback_frontmatter(text) == {"name": "example", "description": "A quoted: value"}


def test_frontmatter_falls_back_without_ruamel(monkeypatch):
    monkeypatch.setitem(sys.modules, "ruamel.yaml", None)
    fm = library._parse_frontmatter('---\nname: x\ndescription: "Hi there"\n---\nbody')
    assert fm == {"name": "x", "description": "Hi there"}


def _write_skill(root: Path, name: str, description: str = "Does a thing.", body: str = "Body text."):
    skill_dir = root / name / "references"
    skill_dir.mkdir(parents=True, exist_ok=True)
    (root / name / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: \"{description}\"\n---\n\n# {name}\n\n{body}\n"
    )


def test_malformed_frontmatter_does_not_break_the_index(monkeypatch, tmp_path):
    skills_dir = tmp_path / "skills"
    _write_skill(skills_dir, "good-skill", "Good skill.", "body alpha")
    broken = skills_dir / "broken-skill"
    broken.mkdir(parents=True)
    (broken / "SKILL.md").write_text("---\nname: broken-skill\ndescription: : : [\n---\nbody")
    monkeypatch.setattr(library, "SKILLS_DIR", skills_dir)
    index = library.load_index()
    assert {s.name for s in index} == {"good-skill", "broken-skill"}
    out = json.loads(tools.list_skills({}))
    assert out["count"] == 2
    assert "error" not in out
    assert json.loads(tools.search_skills({"query": "alpha"}))["matches"][0]["name"] == "good-skill"


def test_index_picks_up_new_skills_without_cache(monkeypatch, tmp_path):
    skills_dir = tmp_path / "skills"
    _write_skill(skills_dir, "first-skill")
    monkeypatch.setattr(library, "SKILLS_DIR", skills_dir)
    assert len(library.load_index()) == 1
    _write_skill(skills_dir, "second-skill")
    assert len(library.load_index()) == 2


def test_read_skill_rejects_symlinks_outside_references(tmp_path):
    skill_dir = tmp_path / "skill"
    refs = skill_dir / "references"
    refs.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text('---\nname: skill\ndescription: "d"\n---\nbody')
    outside = tmp_path / "secret.md"
    outside.write_text("secret")
    (refs / "leak.md").symlink_to(outside)
    skill = library.Skill(
        name="skill", description="d", category="other",
        path=skill_dir / "SKILL.md", references=("leak.md",),
    )
    with pytest.raises(FileNotFoundError):
        library.read_skill(skill, "leak.md")


def test_large_reference_is_truncated_with_flag(monkeypatch, tmp_path):
    skills_dir = tmp_path / "skills"
    _write_skill(skills_dir, "big-skill")
    refs = skills_dir / "big-skill" / "references"
    refs.mkdir(parents=True, exist_ok=True)
    (refs / "big.md").write_text("a" * (library._MAX_REFERENCE_BYTES + 500))
    monkeypatch.setattr(library, "SKILLS_DIR", skills_dir)
    out = json.loads(tools.get_skill({"name": "big-skill", "reference": "big.md"}))
    assert out.get("truncated") is True
    assert len(out["content"]) == library._MAX_REFERENCE_BYTES
    small = json.loads(tools.get_skill({"name": "big-skill"}))
    assert "truncated" not in small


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


def test_plugin_handlers_do_no_network_process_or_file_writes():
    forbidden = []
    active = {"on": False}

    def hook(event, args):
        if not active["on"]:
            return
        if event.startswith("socket.") or event in {"subprocess.Popen", "os.system", "os.posix_spawn", "os.exec"}:
            forbidden.append(event)
        elif event == "open":
            mode = args[1] if len(args) > 1 else None
            if isinstance(mode, str) and any(ch in mode for ch in "wax+"):
                forbidden.append(f"open:{mode}")

    sys.addaudithook(hook)
    active["on"] = True
    try:
        tools.list_skills({})
        tools.search_skills({"query": "write a prd"})
        tools.get_skill({"name": "prd-writer", "reference": "template.md"})
        tools.get_skill({"name": "prd-writer", "reference": "CONNECTORS.md"})
        tools.command_pmprompt("planning")
    finally:
        active["on"] = False
    assert forbidden == []
