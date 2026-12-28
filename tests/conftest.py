"""Test bootstrap: import the plugin directory as the package ``pmprompt_plugin``.

Hermes loads a directory plugin as a package, so relative imports resolve; the
tests mirror that under a stable alias. Hermes core must be importable: run with
a hermes-agent checkout on PYTHONPATH (see README).
"""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

import pytest

PACKAGE = "pmprompt_plugin"
ROOT = Path(__file__).resolve().parents[1]

sys.path[:] = [p for p in sys.path if Path(p or ".").resolve() != ROOT]


def load_plugin_package():
    if PACKAGE in sys.modules:
        return sys.modules[PACKAGE]
    spec = importlib.util.spec_from_file_location(
        PACKAGE, ROOT / "__init__.py", submodule_search_locations=[str(ROOT)])
    module = importlib.util.module_from_spec(spec)
    sys.modules[PACKAGE] = module
    spec.loader.exec_module(module)
    return module


load_plugin_package()


@pytest.fixture
def plugin_root() -> Path:
    return ROOT


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path, monkeypatch):
    home = tmp_path / "os-home" / ".hermes"
    home.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home.parent))
    monkeypatch.setenv("HERMES_HOME", str(home))
    return home


_SKILL_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


class RecordingContext:
    """Stand-in for PluginContext that validates and records what register() asks for."""

    def __init__(self):
        self.skills: dict[str, Path] = {}
        self.tools: dict[str, dict] = {}
        self.commands: dict[str, dict] = {}

    def register_skill(self, name, path, description="", frontmatter=None):
        assert isinstance(name, str) and _SKILL_NAME_RE.match(name), f"invalid skill name: {name!r}"
        assert name not in self.skills, f"duplicate skill: {name}"
        assert isinstance(path, Path) and path.is_file()
        self.skills[name] = path

    def register_tool(self, name, toolset, schema, handler, **kwargs):
        assert isinstance(name, str) and name, name
        assert name not in self.tools, f"duplicate tool: {name}"
        assert isinstance(toolset, str) and toolset, toolset
        assert isinstance(schema, dict), schema
        assert schema.get("name") == name, (name, schema.get("name"))
        assert isinstance(schema.get("description"), str) and schema["description"]
        params = schema.get("parameters")
        assert isinstance(params, dict) and params.get("type") == "object", params
        assert isinstance(params.get("properties"), dict), params
        assert callable(handler)
        self.tools[name] = {"toolset": toolset, "schema": schema, "handler": handler}

    def register_command(self, name, handler, description="", args_hint="", **kwargs):
        assert isinstance(name, str) and name, name
        assert name not in self.commands, f"duplicate command: {name}"
        assert callable(handler)
        self.commands[name] = {"handler": handler, "description": description}


class _PluginRootIsNotATestPackage:
    """The plugin dir is a package (its __init__.py uses relative imports), so pytest would
    collect it as a test Package and import that __init__.py standalone. Collect it as a plain
    directory instead. Same workaround as the official elevenlabs-music plugin."""

    @pytest.hookimpl(tryfirst=True)
    def pytest_collect_directory(self, path, parent):
        if Path(path).resolve() == ROOT:
            return pytest.Dir.from_parent(parent, path=path)
        return None


def pytest_configure(config):
    if not config.pluginmanager.has_plugin("pmprompt-root-as-dir"):
        config.pluginmanager.register(_PluginRootIsNotATestPackage(), "pmprompt-root-as-dir")
