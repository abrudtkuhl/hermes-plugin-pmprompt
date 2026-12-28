"""Tool schemas and handlers for the PMPrompt plugin.

Handlers return JSON strings, the Hermes convention. They only read bundled
files. Errors come back as {"error": ...} instead of raising.
"""

from __future__ import annotations

import json
from typing import Any

from . import library

TOOLSET = "pmprompt"

LIST_SKILLS = {
    "name": "pmprompt_list_skills",
    "description": (
        "List the product management skills bundled with the PMPrompt plugin (PRDs, Shape Up, "
        "Opportunity Solution Trees, OKRs, prioritization, positioning and more), grouped by "
        "category. Optionally filter by category. Use it to see what PM frameworks are available "
        "before picking one. Reads local files only."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "category": {
                "type": "string",
                "description": "Optional category filter.",
                "enum": list(library.CATEGORIES),
            },
        },
        "required": [],
    },
}

SEARCH_SKILLS = {
    "name": "pmprompt_search_skills",
    "description": (
        "Find the PMPrompt product management skill that fits a task, described in plain words, "
        "for example 'write a PRD', 'prioritize features with RICE', 'plan a Shape Up cycle' or "
        "'synthesize customer interviews'. Returns the best matches with their namespaced skill "
        "name (pmprompt:<skill>) to load with skill_view or pmprompt_get_skill. Reads local files only."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The PM task or situation, in the user's words.",
            },
            "limit": {
                "type": "integer",
                "description": "Maximum matches to return (1 to 20, default 5).",
                "default": 5,
                "minimum": 1,
                "maximum": 20,
            },
        },
        "required": ["query"],
    },
}

GET_SKILL = {
    "name": "pmprompt_get_skill",
    "description": (
        "Load a bundled PMPrompt skill's full instructions, or one of its reference files such as "
        "a template or worked example. Accepts a bare name (prd-writer) or namespaced name "
        "(pmprompt:prd-writer). Pass reference='CONNECTORS.md' for how the skills use optional "
        "connectors. Prefer this when you also want the template or example; "
        "skill_view('pmprompt:<skill>') loads the same SKILL.md. Reads local files only."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": "Skill name, e.g. 'prd-writer' or 'pmprompt:shape-up'.",
            },
            "reference": {
                "type": "string",
                "description": (
                    "Optional reference file inside the skill, e.g. 'template.md' or "
                    "'example.md'. Use 'CONNECTORS.md' for connector guidance. Omit to get "
                    "the SKILL.md instructions."
                ),
            },
        },
        "required": ["name"],
    },
}


def _ok(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False)


def _err(message: str, **extra: Any) -> str:
    return json.dumps({"error": message, **extra}, ensure_ascii=False)


def _summary(skill: library.Skill) -> dict:
    return {
        "name": skill.name,
        "skill": skill.qualified_name,
        "category": skill.category,
        "description": skill.description,
        "references": list(skill.references),
    }


def _parse_limit(raw: Any) -> int:
    if raw is None:
        return 5
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise ValueError("limit must be an integer between 1 and 20.")
    if not 1 <= raw <= 20:
        raise ValueError("limit must be between 1 and 20.")
    return raw


def list_skills(args: dict, **_: Any) -> str:
    try:
        args = args or {}
        category = args.get("category") or None
        if category and library.normalize_category(category) not in library.CATEGORIES:
            return _err(f"Unknown category {category!r}.", categories=list(library.CATEGORIES))
        skills = library.list_skills(category)
        grouped: dict[str, list[dict]] = {}
        for skill in skills:
            grouped.setdefault(skill.category, []).append(_summary(skill))
        return _ok({"count": len(skills), "categories": grouped})
    except Exception as exc:  # never raise out of a tool handler
        return _err(f"Could not list PMPrompt skills: {exc}")


def search_skills(args: dict, **_: Any) -> str:
    try:
        args = args or {}
        query = str(args.get("query") or "").strip()
        if not query:
            return _err("query is required. Describe the PM task, e.g. 'write a PRD'.")
        try:
            limit = _parse_limit(args.get("limit"))
        except ValueError as exc:
            return _err(str(exc))
        matches = library.search_skills(query, limit)
        if not matches:
            return _ok({
                "query": query,
                "matches": [],
                "hint": "No bundled skill matched. Call pmprompt_list_skills to browse all of them, "
                        "or load pmprompt:pm-navigator for routing advice.",
            })
        return _ok({
            "query": query,
            "matches": [{**_summary(s), "score": score} for s, score in matches],
            "next": "Load the best match with skill_view('<skill>') or pmprompt_get_skill.",
        })
    except Exception as exc:
        return _err(f"Could not search PMPrompt skills: {exc}")


def get_skill(args: dict, **_: Any) -> str:
    try:
        args = args or {}
        name = str(args.get("name") or "").strip()
        if not name:
            return _err("name is required, e.g. 'prd-writer'.")
        skill = library.get_skill(name)
        if skill is None:
            close = [s.name for s, _score in library.search_skills(name.replace("-", " "), 5)]
            return _err(f"No bundled PMPrompt skill named {name!r}.", did_you_mean=close)
        reference = args.get("reference") or None
        try:
            label, text, truncated = library.read_skill(skill, str(reference) if reference else None)
        except FileNotFoundError as exc:
            return _err(str(exc), references=list(skill.references))
        payload = {**_summary(skill), "file": label, "content": text}
        if truncated:
            payload["truncated"] = True
        return _ok(payload)
    except Exception as exc:
        return _err(f"Could not load PMPrompt skill: {exc}")


def command_pmprompt(raw_args: str) -> str:
    """/pmprompt [category | search words]: browse or search the bundled PM skills."""
    try:
        raw = (raw_args or "").strip()
        if raw.lower() in ("help", "-h", "--help"):
            return ("Usage: /pmprompt [category] or /pmprompt <search words>. "
                    "Categories: " + ", ".join(library.CATEGORIES))
        key = library.normalize_category(raw.strip("\"'"))
        if not raw or key in library.CATEGORIES:
            skills = library.list_skills(key if raw else None)
            lines = [f"PMPrompt skills ({len(skills)}):"]
            current = None
            for s in skills:
                if s.category != current:
                    current = s.category
                    lines.append(f"[{current}]")
                lines.append(f"  {s.qualified_name}: {s.description}")
            return "\n".join(lines)
        matches = library.search_skills(raw, 5)
        if not matches:
            return f"No PMPrompt skill matched {raw!r}. Try /pmprompt to list them all."
        return "\n".join([f"PMPrompt matches for {raw!r}:"] + [
            f"  {s.qualified_name}: {s.description}" for s, _ in matches
        ])
    except Exception as exc:  # slash commands return text, never raise into the host
        return f"PMPrompt error: {exc}"
