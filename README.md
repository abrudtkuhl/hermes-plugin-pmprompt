# PMPrompt for Hermes Agent

Product management skills for [Hermes Agent](https://github.com/NousResearch/hermes-agent), from [PMPrompt](https://pmprompt.com).

This plugin bundles the 39 open-source PMPrompt skills: writing and reviewing PRDs, Shape Up and shaping, Opportunity Solution Trees, Jobs-to-be-Done, OKRs, roadmaps, RICE prioritization, positioning, experiments, metrics reviews, launch plans and stakeholder updates. It adds three small read-only tools and a `/pmprompt` command so the agent can find the right framework fast.

## What you get

- **39 skills**, loaded as `pmprompt:<skill>`, for example `pmprompt:prd-writer` or `pmprompt:opportunity-solution-trees`. They show up in `skills_list` and in the agent's available skills while the plugin is enabled.
- **`pmprompt_list_skills`**: list every bundled skill, grouped by category, or filter by one category.
- **`pmprompt_search_skills`**: describe a task in plain words ("prioritize features", "synthesize customer interviews") and get the best matching skills.
- **`pmprompt_get_skill`**: load a skill's instructions, or one of its templates or worked examples (`template.md`, `example.md`). Pass `reference: "CONNECTORS.md"` for how skills treat optional connectors.
- **`/pmprompt`**: a slash command to browse or search the skills yourself. Try `/pmprompt`, `/pmprompt planning`, or `/pmprompt write a prd`.

Categories: start-here, discovery, validation, requirements, planning, launch-and-communication, metrics-and-feedback, strategy-and-pricing, team.

## Install

From GitHub:

```bash
hermes plugins install abrudtkuhl/hermes-plugin-pmprompt
hermes plugins enable pmprompt
```

Downloaded plugins start disabled, so the `enable` step is needed. If your Hermes asks about enabling, say yes.

From a local checkout, copy this directory to `~/.hermes/plugins/pmprompt/` and run `hermes plugins enable pmprompt`.

Source: [github.com/abrudtkuhl/hermes-plugin-pmprompt](https://github.com/abrudtkuhl/hermes-plugin-pmprompt)

Then ask Hermes something like "Help me write a PRD for saved searches" or "Which PM framework fits a pricing change?"

## Disclosure

- **Local only.** The plugin reads the skill files bundled in its own folder. It makes no network calls, needs no API keys or accounts, runs no shell commands, starts no background processes, and writes no files of its own (loading the plugin lets Python write its usual `__pycache__`).
- **No dependencies.** `pyproject.toml` declares none.
- **Skills are instructions.** Some skills mention optional connectors (Linear, Notion, analytics tools and so on) and say to use them only if they are already connected. This plugin does not install or configure any connector or MCP server. If nothing is connected, the skills work from what you paste or attach.
- **Source.** The skills are copied unchanged from [pmprompt/claude-plugin-product-management](https://github.com/pmprompt/claude-plugin-product-management) release 0.8.1 (commit `ee55c0d`). `CONNECTORS.md` is adapted from the same release to note that this plugin ships no `.mcp.json` or connectors. See [SOURCE.md](SOURCE.md).

## Layout

```
hermes-plugin-pmprompt/
├── plugin.yaml        # manifest: name, version, declared tools
├── __init__.py        # register(ctx): skills, tools, /pmprompt
├── library.py         # read-only index, search and file loading
├── tools.py           # tool schemas, handlers, slash command
├── skills/            # 39 PMPrompt skills, each with SKILL.md and references/
├── CONNECTORS.md      # adapted from upstream: how skills treat optional connectors
├── SOURCE.md          # upstream repo, commit and refresh notes
├── NOTICE             # third-party attribution from upstream
├── LICENSE            # MIT
├── pyproject.toml
└── tests/
```

## Develop

Run the tests against a hermes-agent checkout with an interpreter that has Hermes's own dependencies (the hermes-agent virtualenv is the easiest choice) plus pytest and PyYAML:

```bash
HERMES_AGENT_REPO=/path/to/hermes-agent PYTHONPATH=/path/to/hermes-agent \
  /path/to/hermes-agent/.venv/bin/python -m pytest -q
/path/to/hermes-agent/.venv/bin/python -m hermes_cli.main plugins validate .
/path/to/hermes-agent/.venv/bin/python -m hermes_cli.main plugins doctor . --ci
```

If pytest or PyYAML is not installed in the Hermes venv, add them there (for example `uv pip install pytest pyyaml` with that environment active). With Hermes on `PYTHONPATH`, the integration tests find the checkout automatically; otherwise set `HERMES_AGENT_REPO` explicitly.

## License

MIT. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
