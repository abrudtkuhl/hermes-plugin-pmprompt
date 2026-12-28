"""Checks on the plugin's own published copy."""

from tests.conftest import ROOT


def test_catalog_draft_is_not_shipped():
    assert not (ROOT / "catalog-entry-draft.yaml").exists()


def test_readme_points_at_the_public_repo():
    readme = (ROOT / "README.md").read_text()
    assert "https://github.com/abrudtkuhl/hermes-plugin-pmprompt" in readme
    assert "<REPO_URL>" not in readme and "<COMMIT_SHA>" not in readme


def test_new_copy_has_no_em_dashes():
    for name in ("README.md", "SOURCE.md", "plugin.yaml",
                 "__init__.py", "library.py", "tools.py"):
        assert "\u2014" not in (ROOT / name).read_text(), name
