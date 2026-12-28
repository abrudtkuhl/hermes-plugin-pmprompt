"""Integration tests against a real Hermes Agent checkout.

These load the plugin the way Hermes does (discovery, enable list, register(ctx))
and then use Hermes's own skill_view to read a bundled skill.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from tests.conftest import ROOT

HERMES_REPO = Path(os.environ.get("HERMES_AGENT_REPO", "/workspace/hermes-ref/hermes-agent"))


@pytest.fixture
def installed(monkeypatch):
    home = Path(os.environ["HERMES_HOME"])
    dest = home / "plugins" / "pmprompt"
    shutil.copytree(ROOT, dest, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    (home / "config.yaml").write_text(yaml.safe_dump({"plugins": {"enabled": ["pmprompt"]}}))
    from hermes_cli import plugins as plugins_mod

    monkeypatch.setattr(plugins_mod, "_plugin_manager", plugins_mod.PluginManager())
    plugins_mod.discover_plugins(force=True)
    return plugins_mod.get_plugin_manager()


def test_hermes_loads_plugin_and_registers_everything(installed):
    loaded = installed._plugins.get("pmprompt")
    assert loaded is not None, sorted(installed._plugins)
    assert loaded.enabled, loaded.error
    assert not loaded.error, loaded.error
    skills = installed.list_plugin_skills("pmprompt")
    assert len(skills) == 39
    assert "prd-writer" in skills
    from tools.registry import registry

    for tool in ("pmprompt_list_skills", "pmprompt_search_skills", "pmprompt_get_skill"):
        assert registry.get_entry(tool) is not None, tool


def test_skill_view_loads_bundled_skill_through_hermes(installed):
    from tools.skills_tool import skill_view

    out = json.loads(skill_view("pmprompt:shape-up"))
    assert out.get("success", True) is not False, out
    assert "Shape Up" in json.dumps(out)


def test_registered_tool_handler_runs_through_registry(installed):
    from tools.registry import registry

    entry = registry.get_entry("pmprompt_search_skills")
    data = json.loads(entry.handler({"query": "write a prd"}))
    assert data["matches"][0]["name"] == "prd-writer"


def test_manifest_declares_exactly_the_registered_tools():
    manifest = yaml.safe_load((ROOT / "plugin.yaml").read_text())
    assert set(manifest["provides_tools"]) == {
        "pmprompt_list_skills", "pmprompt_search_skills", "pmprompt_get_skill"}
    assert manifest["name"] == "pmprompt"


def _hermes_cli(*args):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(HERMES_REPO)
    return subprocess.run(
        [sys.executable, "-m", "hermes_cli.main", "plugins", *args],
        cwd=HERMES_REPO, env=env, capture_output=True, text=True, timeout=300,
    )


@pytest.mark.skipif(not HERMES_REPO.is_dir(), reason="hermes-agent checkout not found")
def test_hermes_plugins_validate_passes():
    proc = _hermes_cli("validate", str(ROOT))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "Validation passed" in proc.stdout


@pytest.mark.skipif(not HERMES_REPO.is_dir(), reason="hermes-agent checkout not found")
def test_hermes_plugins_doctor_passes():
    proc = _hermes_cli("doctor", str(ROOT), "--ci")
    assert proc.returncode == 0, proc.stdout + proc.stderr
