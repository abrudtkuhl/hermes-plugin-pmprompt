"""PMPrompt skill library: read-only index over the bundled skills.

Everything here reads files inside this plugin directory only. No network, no
credentials, no writes. Frontmatter is read with ruamel.yaml when available,
with a small line-based fallback when YAML is unavailable or invalid.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

PLUGIN_NAME = "pmprompt"
PLUGIN_DIR = Path(__file__).resolve().parent
SKILLS_DIR = PLUGIN_DIR / "skills"
CONNECTORS_REFERENCE = "CONNECTORS.md"

# Grouping follows the routing table in the bundled pm-navigator skill.
CATEGORIES: dict[str, tuple[str, ...]] = {
    "start-here": ("pm-navigator",),
    "discovery": (
        "shaping", "breadboarding", "opportunity-solution-trees", "jobs-to-be-done", "design-sprint",
    ),
    "validation": ("trustworthy-experiments", "ab-test-designer", "pmf-survey"),
    "requirements": (
        "working-backwards", "prd-writer", "review-spec", "user-stories",
        "agent-spec-generator", "ai-ship-bar",
    ),
    "planning": (
        "feature-prioritization-assistant", "okrs", "roadmap-update", "sprint-planning", "shape-up",
    ),
    "launch-and-communication": (
        "positioning-canvas", "strategic-narrative", "launch-plan",
        "stakeholder-update-generator", "meeting-synthesis",
    ),
    "metrics-and-feedback": (
        "metrics-review", "user-feedback-synthesizer", "growth-loops",
        "product-led-growth", "product-led-seo",
    ),
    "strategy-and-pricing": (
        "seven-powers", "competitive-analysis-framework", "monetizing-innovation",
        "thinking-in-bets", "hierarchy-of-engagement", "hierarchy-of-marketplaces", "hooked-model",
    ),
    "team": ("radical-candor", "propose-rule"),
}

_CATEGORY_OF = {name: cat for cat, names in CATEGORIES.items() for name in names}

_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
_WORD_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    "a an and are as at be by do for from how i in is it me my of on or our that the this to we "
    "what when which with you your want need help please can should would".split()
)
_MAX_REFERENCE_BYTES = 200_000
_MIN_LIMIT, _MAX_LIMIT = 1, 20
# Small stem-level synonym map for common PM wording ("goals" should find OKRs).
_TERM_ALIASES: dict[str, tuple[str, ...]] = {
    "goal": ("okr", "objectiv"),
    "okr": ("goal", "objectiv"),
    "objectiv": ("goal", "okr"),
}


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    category: str
    path: Path
    references: tuple[str, ...] = field(default_factory=tuple)

    @property
    def qualified_name(self) -> str:
        return f"{PLUGIN_NAME}:{self.name}"


def normalize_category(category: str) -> str:
    """Canonical category key: lowercase, spaces and underscores become hyphens."""
    return str(category).strip().lower().replace(" ", "-").replace("_", "-")


def _fallback_frontmatter(text: str) -> dict:
    """Minimal top-level `key: value` reader used when YAML is unavailable or invalid."""
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    data: dict[str, str] = {}
    for line in text[3:end].splitlines():
        if not line.strip() or line.lstrip().startswith("#") or line[:1].isspace():
            continue
        key, sep, value = line.partition(":")
        key = key.strip()
        if not sep or not key:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        data[key] = value
    return data


def _parse_frontmatter(text: str) -> dict:
    """Read a SKILL.md frontmatter block with ruamel.yaml (ships with Hermes).

    Deliberately does not import Hermes internals: the catalog warns on private
    core imports. Falls back to a minimal key/value reader if YAML is unavailable
    or the block is malformed.
    """
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    block = text[3:end]
    try:
        from ruamel.yaml import YAML

        data = YAML(typ="safe").load(block)
        return dict(data) if isinstance(data, dict) else {}
    except Exception:
        return _fallback_frontmatter(text)


def _body(text: str) -> str:
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            nl = text.find("\n", end + 1)
            return text[nl + 1:] if nl != -1 else ""
    return text


def _inside(path: Path, directory: Path) -> bool:
    """True when *path* resolves to a file inside *directory* (symlinks included)."""
    try:
        resolved = path.resolve(strict=True)
        root = directory.resolve(strict=True)
    except OSError:
        return False
    if not resolved.is_file():
        return False
    return resolved == root or resolved.is_relative_to(root)


def _skill_references(refs_dir: Path) -> tuple[str, ...]:
    if not refs_dir.is_dir():
        return ()
    try:
        return tuple(sorted(
            p.name for p in refs_dir.glob("*.md") if _inside(p, refs_dir)
        ))
    except OSError:
        return ()


def load_index() -> tuple[Skill, ...]:
    """Read the bundled skill index from disk. No caching, so updates show up immediately."""
    skills: list[Skill] = []
    if not SKILLS_DIR.is_dir():
        return ()
    try:
        children = sorted(SKILLS_DIR.iterdir())
    except OSError as exc:
        logger.warning("PMPrompt: could not read skills directory: %s", exc)
        return ()
    for child in children:
        md = child / "SKILL.md"
        if not child.is_dir() or not md.is_file():
            continue
        try:
            text = md.read_text(encoding="utf-8-sig", errors="replace")
            fm = _parse_frontmatter(text)
        except Exception as exc:  # one bad skill file must not poison the whole index
            logger.warning("PMPrompt: could not read skill metadata %s: %s", md, exc)
            fm = {}
        refs = _skill_references(child / "references")
        skills.append(Skill(
            name=child.name,
            description=str(fm.get("description") or "").strip(),
            category=_CATEGORY_OF.get(child.name, "other"),
            path=md,
            references=refs,
        ))
    return tuple(skills)


def get_skill(name: str) -> Skill | None:
    """Look up by bare name (prd-writer) or qualified name (pmprompt:prd-writer)."""
    name = (name or "").strip()
    if name.startswith(PLUGIN_NAME + ":"):
        name = name[len(PLUGIN_NAME) + 1:]
    if not _NAME_RE.match(name):
        return None
    for skill in load_index():
        if skill.name == name:
            return skill
    return None


def list_skills(category: str | None = None) -> list[Skill]:
    skills = list(load_index())
    if category:
        want = normalize_category(category)
        skills = [s for s in skills if s.category == want]
    order = {cat: i for i, cat in enumerate(CATEGORIES)}
    return sorted(skills, key=lambda s: (order.get(s.category, 99), s.name))


def _tokens(text: str) -> list[str]:
    return [t for t in _WORD_RE.findall(text.lower()) if t not in _STOPWORDS and len(t) > 1]


def _stem(word: str) -> str:
    w = word.lower()
    if len(w) > 4 and w.endswith("ies"):
        w = w[:-3] + "y"
    elif len(w) > 6 and w.endswith("ization"):
        w = w[:-7]
    elif len(w) > 5 and w.endswith("izer"):
        w = w[:-4]
    elif len(w) > 5 and w.endswith("ize"):
        w = w[:-3]
    elif len(w) > 5 and w.endswith("ing"):
        w = w[:-3]
    elif len(w) > 4 and w.endswith("ed"):
        w = w[:-2]
    elif len(w) > 5 and w.endswith("ic"):
        w = w[:-2]
    elif len(w) > 4 and w.endswith("es") and (
        w[-3] in "sxz" or w.endswith(("ches", "shes"))
    ):
        w = w[:-2]
    elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        w = w[:-1]
    if len(w) > 3 and w.endswith("e"):
        w = w[:-1]
    if len(w) > 3 and w.endswith("y"):
        w = w[:-1]
    return w


def _normalize_limit(limit: object) -> int:
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise TypeError("limit must be an integer between 1 and 20")
    if not _MIN_LIMIT <= limit <= _MAX_LIMIT:
        raise ValueError("limit must be between 1 and 20")
    return limit


def search_skills(query: str, limit: int = 5) -> list[tuple[Skill, float]]:
    """Rank bundled skills for a plain-language PM task.

    Weighted term overlap: skill name counts most, then description, then the
    SKILL.md body (capped so long skills do not win on length alone). An
    ordered phrase bonus applies only when the query's tokens appear as a
    contiguous run of tokens in the skill name.
    """
    limit = _normalize_limit(limit)
    raw_tokens = _tokens(query or "")
    terms = {_stem(t) for t in raw_tokens}
    if not terms:
        return []
    expanded = set(terms)
    for term in terms:
        expanded.update(_TERM_ALIASES.get(term, ()))
    terms = expanded
    query_stems = [_stem(t) for t in raw_tokens]
    scored: list[tuple[Skill, float]] = []
    for skill in load_index():
        name_tokens = _tokens(skill.name.replace("-", " "))
        name_stems = [_stem(t) for t in name_tokens]
        name_terms = set(name_stems)
        desc_terms = {_stem(t) for t in _tokens(skill.description)}
        body = _body(skill.path.read_text(encoding="utf-8-sig", errors="replace"))
        body_counts: dict[str, int] = {}
        for t in _tokens(body):
            st = _stem(t)
            body_counts[st] = body_counts.get(st, 0) + 1
        score = 0.0
        for term in terms:
            if term in name_terms:
                score += 6.0
            if term in desc_terms:
                score += 4.0
            hits = body_counts.get(term, 0)
            if hits:
                score += min(hits, 5) * 0.4
        if len(query_stems) >= 2 and len(query_stems) <= len(name_stems):
            width = len(query_stems)
            if any(name_stems[i:i + width] == query_stems for i in range(len(name_stems) - width + 1)):
                score += 4.0
        if score > 0:
            scored.append((skill, round(score, 2)))
    scored.sort(key=lambda pair: (-pair[1], pair[0].name))
    return scored[:limit]


def _read_text(path: Path, max_bytes: int | None = None) -> tuple[str, bool]:
    data = path.read_bytes()
    truncated = False
    if max_bytes is not None and len(data) > max_bytes:
        data = data[:max_bytes]
        truncated = True
    return data.decode("utf-8-sig", errors="replace"), truncated


def read_skill(skill: Skill, reference: str | None = None) -> tuple[str, str, bool]:
    """Return (label, text, truncated) for a skill's SKILL.md or one reference file.

    reference must name a file listed in the skill's references folder, or be
    CONNECTORS.md for the plugin's connector guidance. Anything else (paths,
    "..", symlinks escaping the references folder, other files) is refused.
    """
    if not reference:
        text, _ = _read_text(skill.path)
        return skill.path.name, text, False
    ref = reference.strip()
    if ref.startswith("references/"):
        ref = ref[len("references/"):]
    if ref == CONNECTORS_REFERENCE:
        path = PLUGIN_DIR / CONNECTORS_REFERENCE
        if not _inside(path, PLUGIN_DIR):
            raise FileNotFoundError("CONNECTORS.md is not available in this plugin.")
        text, truncated = _read_text(path)
        return CONNECTORS_REFERENCE, text, truncated
    if ref not in skill.references:
        raise FileNotFoundError(
            f"{skill.name} has no reference {reference!r}. Available: "
            + (", ".join(skill.references) or "none")
            + f" (or {CONNECTORS_REFERENCE})"
        )
    refs_dir = skill.path.parent / "references"
    path = refs_dir / ref
    if not _inside(path, refs_dir):
        raise FileNotFoundError(
            f"{skill.name} reference {reference!r} is not a regular file in its references folder."
        )
    text, truncated = _read_text(path, _MAX_REFERENCE_BYTES)
    return f"references/{ref}", text, truncated
