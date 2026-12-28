Bundled skills source
=====================

The files under skills/ are copied unchanged from the open-source PMPrompt
product management plugin:

  repository: https://github.com/pmprompt/claude-plugin-product-management
  commit:     ee55c0d4f35e31d29227d61f817580f5d684517b
  release:    0.8.1
  license:    MIT (see LICENSE and NOTICE)

NOTICE is copied from the same commit. NOTICE records the skills adapted from
David Turner's product-skills (MIT, Copyright (c) 2025 David Turner).
CONNECTORS.md is adapted from the same commit: the connector guidance is kept,
but the references to a bundled `.mcp.json` are reworded because this plugin
does not ship or configure MCP servers.

To refresh, copy skills/ and NOTICE from a newer release of that repository,
re-apply the CONNECTORS.md note for this plugin, update the commit above, and
run the test suite.
