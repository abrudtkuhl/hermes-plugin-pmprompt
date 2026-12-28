"""PMPrompt plugin for Hermes Agent: product management skills and lookup tools.

Registers the 39 open-source PMPrompt skills (from
github.com/pmprompt/claude-plugin-product-management) as read-only plugin
skills named pmprompt:<skill>, three read-only lookup tools, and a /pmprompt
slash command. Everything is local: no network calls, no API keys, and no
files written by the plugin itself.
"""

from __future__ import annotations

import logging
from pathlib import Path

from . import library, tools

logger = logging.getLogger(__name__)

_TOOLS = (
    (tools.LIST_SKILLS, tools.list_skills),
    (tools.SEARCH_SKILLS, tools.search_skills),
    (tools.GET_SKILL, tools.get_skill),
)


def register(ctx) -> None:
    skills_dir = Path(__file__).resolve().parent / "skills"
    registered = 0
    for child in sorted(skills_dir.iterdir()) if skills_dir.is_dir() else []:
        skill_md = child / "SKILL.md"
        if child.is_dir() and skill_md.is_file():
            try:
                ctx.register_skill(child.name, skill_md)
                registered += 1
            except Exception as exc:  # one bad skill must not take the plugin down
                logger.warning("PMPrompt: could not register skill %s: %s", child.name, exc)
    logger.debug("PMPrompt: registered %d skills", registered)

    for schema, handler in _TOOLS:
        ctx.register_tool(
            name=schema["name"],
            toolset=tools.TOOLSET,
            schema=schema,
            handler=handler,
            description=schema["description"],
        )

    ctx.register_command(
        "pmprompt",
        handler=tools.command_pmprompt,
        description="List or search the bundled PMPrompt product management skills",
        args_hint="[category or search words]",
    )


__all__ = ["register"]
