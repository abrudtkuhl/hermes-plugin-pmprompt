"""PMPrompt skill library: read-only index over the bundled skills.

Everything here reads files inside this plugin directory only. No network, no
credentials, no writes. Hermes core is imported lazily and only for its public
 
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

PLUGIN_NAME = "pmprompt"
PLUGIN_DIR = Path(__file__).resolve().parent
SKILLS_DIR = PLUGIN_DIR / "skills"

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


def _parse_frontmatter(text: str) -> dict:
    """Read a SKILL.md frontmatter block with ruamel.yaml (ships with Hermes).

    Deliberately does not import Hermes internals: the catalog warns on private
    core imports. Falls back to a minimal key/value reader if YAML is unavailable.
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


@lru_cache(maxsize=1)
def load_index() -> tuple[Skill, ...]:
    skills: list[Skill] = []
    if not SKILLS_DIR.is_dir():
        return ()
    for child in sorted(SKILLS_DIR.iterdir()):
        md = child / "SKILL.md"
        if not child.is_dir() or not md.is_file():
            continue
        fm = _parse_frontmatter(md.read_text(encoding="utf-8-sig", errors="replace"))
        refs_dir = child / "references"
        refs = tuple(sorted(p.name for p in refs_dir.glob("*.md"))) if refs_dir.is_dir() else ()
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
        want = category.strip().lower().replace(" ", "-").replace("_", "-")
        skills = [s for s in skills if s.category == want]
    order = {cat: i for i, cat in enumerate(CATEGORIES)}
    return sorted(skills, key=lambda s: (order.get(s.category, 99), s.name))


def _tokens(text: str) -> list[str]:
    return [t for t in _WORD_RE.findall(text.lower()) if t not in _STOPWORDS and len(t) > 1]


def _stem(word: str) -> str:
    for suffix in ("ing", "ies", "es", "s"):
        if len(word) > len(suffix) + 2 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def search_skills(query: str, limit: int = 5) -> list[tuple[Skill, float]]:
    """Rank bundled skills for a plain-language PM task.

    Weighted term overlap: skill name counts most, then description, then the
    SKILL.md body (capped so long skills do not win on length alone).
    """
    terms = {_stem(t) for t in _tokens(query or "")}
    if not terms:
        return []
    scored: list[tuple[Skill, float]] = []
    for skill in load_index():
        name_terms = {_stem(t) for t in _tokens(skill.name.replace("-", " "))}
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
                score += 3.0
            hits = body_counts.get(term, 0)
            if hits:
                score += min(hits, 5) * 0.4
        phrase = (query or "").strip().lower()
        if phrase and phrase in skill.name.replace("-", " "):
            score += 4.0
        if score > 0:
            scored.append((skill, round(score, 2)))
    scored.sort(key=lambda pair: (-pair[1], pair[0].name))
    return scored[: max(1, min(int(limit or 5), 20))]


def read_skill(skill: Skill, reference: str | None = None) -> tuple[str, str]:
    """Return (label, text) for a skill's SKILL.md or one of its reference files.

    reference must name a file listed in the skill's references folder;
    anything else (paths, "..", other files) is refused.
    """
    if not reference:
        return skill.path.name, skill.path.read_text(encoding="utf-8-sig", errors="replace")
    ref = reference.strip()
    if ref.startswith("references/"):
        ref = ref[len("references/"):]
    if ref not in skill.references:
        raise FileNotFoundError(
            f"{skill.name} has no reference {reference!r}. Available: "
            + (", ".join(skill.references) or "none")
        )
    path = skill.path.parent / "references" / ref
    data = path.read_bytes()[:_MAX_REFERENCE_BYTES]
    return f"references/{ref}", data.decode("utf-8-sig", errors="replace")
