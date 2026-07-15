# Microsoft Clarity CLI and Agent Skill

A brand-neutral toolkit for connecting Microsoft Clarity to AI agents, keeping a local PostgreSQL warehouse, sampling recordings by friction pattern, and producing evidence-backed UX and conversion recommendations.

This repository is intentionally client-safe. Brand names, project tokens, database credentials, schedules, private URLs, replay data, and reporting destinations stay in local configuration that is ignored by Git.

## Included

- `ms-clarity` Python CLI for configuration, diagnostics, MCP startup, warehouse sync, status, and Markdown reports
- Installable `microsoft-clarity` skill for Codex and Hermes-compatible agents
- Microsoft Clarity MCP server integration pinned to the current upstream release
- Raw-first PostgreSQL warehouse with aggregate metric rows and focused recording samples
- Daily API-call budget guard and a PostgreSQL advisory lock for concurrent runs
- New-client onboarding instructions and a copyable agent handoff prompt
- CI, package tests, skill validation, and public-safety scanning

## Quick start

```bash
git clone https://github.com/holdenjrussell/ms-clarity-cli.git
cd ms-clarity-cli
./scripts/bootstrap.sh --dry-run
./scripts/bootstrap.sh --target codex --target hermes
ms-clarity configure
ms-clarity doctor
ms-clarity mcp-check
```

The configuration command asks for the client label, PostgreSQL URL, and Clarity Data Export API token without echoing the token. It stores them outside the repository with owner-only permissions.

`mcp-check` negotiates with the local MCP server and verifies its tools without making a Clarity analytics or recording request.

Initialize the warehouse after PostgreSQL is ready:

```bash
ms-clarity warehouse init
ms-clarity warehouse status
```

Fetch live data only after reviewing the call budget. Microsoft Clarity limits Data Export API use per project.

```bash
ms-clarity warehouse backfill --days 30 --max-calls 9 --insight-calls 6
```

Generate a brand-local Markdown data-source report:

```bash
ms-clarity report --output ./artifacts/clarity-source.md
```

## Set up a new client

Give the new agent [the setup guide](docs/NEW_CLIENT_SETUP.md) or paste [the handoff prompt](examples/new-agent-prompt.md). The agent should run the repository validator before configuring any credential.

For MCP client snippets that never embed the token:

```bash
ms-clarity agent-config codex
ms-clarity agent-config hermes
ms-clarity agent-config claude-desktop
```

## Local PostgreSQL option

An optional PostgreSQL 17 Compose service is included for development or a self-contained client install. Copy `.env.example` to `.env`, replace the placeholder password, and bind only to localhost as provided.

```bash
docker compose up -d postgres
```

## Development and verification

```bash
./scripts/validate-repo.sh
./scripts/smoke-clean-home.sh
```

See [architecture and portability](docs/ARCHITECTURE.md) for the client-isolation model and [source parity](docs/SOURCE_PARITY.md) for the mapping from the original operational skill to this generic package.

## Privacy and safety

- Never commit `.env`, client profiles, API tokens, raw responses, recording payloads, or replay URLs.
- Prefer aggregate warehouse analysis before opening individual recordings.
- Treat session data as potentially identifying even when Clarity masks page content.
- Keep recommendations read-only until a human approves site, tracking, or campaign changes.
- Do not claim a broad UX issue from one recording unless it proves a hard bug.
