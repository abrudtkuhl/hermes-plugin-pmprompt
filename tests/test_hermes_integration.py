"""Integration tests against a real Hermes Agent checkout.

These load the plugin the way Hermes does (discovery, enable list, register(ctx))
and then use Hermes's own skill_view to read a bundled skill.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from tests.conftest import ROOT, RecordingContext, load_plugin_package


def _hermes_repo() -> Path | None:
    env = os.environ.get("HERMES_AGENT_REPO")
    if env:
        return Path(env)
    try:
        spec = importlib.util.find_spec("hermes_cli")
    except (ImportError, ValueError):
        return None
    locations = list(spec.submodule_search_locations or []) if spec else []
    return Path(locations[0]).parent if locations else None


HERMES_REPO = _hermes_repo()
HERMES_AVAILABLE = bool(HERMES_REPO and HERMES_REPO.is_dir())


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
    plugin = load_plugin_package()
    ctx = RecordingContext()
    plugin.register(ctx)
    assert set(manifest["provides_tools"]) == set(ctx.tools)
    assert manifest["name"] == "pmprompt"
    for name, entry in ctx.tools.items():
        assert entry["schema"]["name"] == name


def _hermes_cli(*args):
    env = dict(os.environ)
    existing = env.get("PYTHONPATH")
    env["PYTHONPATH"] = os.pathsep.join(
        part for part in [str(HERMES_REPO) if HERMES_REPO else "", existing or ""] if part
    )
    return subprocess.run(
        [sys.executable, "-m", "hermes_cli.main", "plugins", *args],
        cwd=HERMES_REPO or ROOT, env=env, capture_output=True, text=True, timeout=300,
    )


@pytest.mark.skipif(
    not HERMES_AVAILABLE,
    reason="no Hermes Agent checkout on PYTHONPATH; set HERMES_AGENT_REPO=/path/to/hermes-agent",
)
def test_hermes_plugins_validate_passes():
    proc = _hermes_cli("validate", str(ROOT))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "Validation passed" in proc.stdout


@pytest.mark.skipif(
    not HERMES_AVAILABLE,
    reason="no Hermes Agent checkout on PYTHONPATH; set HERMES_AGENT_REPO=/path/to/hermes-agent",
)
def test_hermes_plugins_doctor_passes():
    proc = _hermes_cli("doctor", str(ROOT), "--ci")
    assert proc.returncode == 0, proc.stdout + proc.stderr
