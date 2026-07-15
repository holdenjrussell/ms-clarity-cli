# New agent handoff prompt

Copy the text below into the new client agent workspace.

```text
Set up Microsoft Clarity for this client from https://github.com/holdenjrussell/ms-clarity-cli.git.

Clone the repository, read AGENTS.md and docs/NEW_CLIENT_SETUP.md completely, then run the repository validator and bootstrap dry run before changing anything. Keep all client names, domains, tokens, database credentials, schedules, reports, and recording data outside the repository.

Install the CLI and the skill for the agent runtimes on this machine. Ask me only for the intended client label, PostgreSQL destination, and Clarity Data Export API token if they cannot be discovered safely. Request the token through the hidden ms-clarity configure prompt, never in chat or a command-line argument.

Run ms-clarity doctor, initialize the warehouse twice to prove idempotency, generate token-free MCP config snippets, and verify MCP tool discovery. Do not make a live Clarity export call until you show me the remaining local call budget and receive approval for that call. Do not install a scheduler or post reports externally without separate approval.

Finish with the exact account/project scope you verified, install paths, doctor result, warehouse status, MCP discovery result, and any unverified gap. Do not report success from file edits alone.
```
