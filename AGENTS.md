# Agent Instructions: Microsoft Clarity CLI

This repository is a reusable, brand-neutral Microsoft Clarity integration. It must remain safe to clone for a new client without carrying data or assumptions from another client.

## Definition of done for a new client

A setup is complete only when all of these are true:

1. The agent has read this file, `README.md`, `docs/NEW_CLIENT_SETUP.md`, and `skills/microsoft-clarity/SKILL.md`.
2. `./scripts/validate-repo.sh` passes before any client credential is added.
3. The CLI and skill are installed as real files, not symlink-dependent copies.
4. `ms-clarity configure` stores the client token and database URL outside the clone with owner-only permissions.
5. `ms-clarity doctor` passes.
6. `ms-clarity warehouse init` and `ms-clarity warehouse status` succeed against the intended client database.
7. The MCP client uses `ms-clarity mcp`, so the token is not embedded in agent configuration.
8. `ms-clarity mcp-check` finds the Clarity tools. A live analytics call is optional because it consumes project call budget.

## Client isolation rules

- Never hardcode a brand name, domain, project ID, database name, channel ID, user path, or schedule in tracked files.
- Keep all client-specific values in the local config file, environment, an ignored `clients/` directory, or the client workspace that consumes this repo.
- Never commit `.env`, generated reports, API payloads, recording URLs, heatmaps, screenshots, or database dumps.
- Never print or paste the Clarity token. Use the hidden prompt in `ms-clarity configure` or `--token-stdin`.
- Run `python scripts/scan-public-safety.py` before every commit and push.
- If a client-specific workflow needs extra instructions, add them in that client workspace. Do not put them in this generic skill.

## Engineering contract

- Read a file before changing it and search for all callers of changed public functions.
- Keep raw API responses before derived metric or recording rows.
- Preserve the ten-call local budget guard. Default scheduled syncs should use no more than nine calls so one remains for investigation.
- Keep syncs fail-loud and single-run. The PostgreSQL advisory lock must cover live API calls.
- Validate SQL identifiers and parameterize values. Never interpolate untrusted identifiers without validation and quoting.
- Test empty payloads, malformed payloads, non-2xx responses, unicode client labels, repeated initialization, and concurrent-run refusal.
- Do not perform live Clarity API calls in tests or CI.
- Use aggregate evidence and anonymized examples in reports.

## Capability parity contract

Changes must preserve these generic capabilities unless the change explicitly updates `docs/SOURCE_PARITY.md`:

- secure token configuration
- MCP wrapper for analytics, recording, and documentation tools
- raw-first PostgreSQL storage
- flattened metric rows by dimensions
- focused recording buckets
- local API-call accounting
- status and run history
- Markdown source report
- Codex and Hermes-compatible skill installation

## Commands

```bash
./scripts/validate-repo.sh
./scripts/smoke-clean-home.sh
ms-clarity doctor
ms-clarity mcp-check
ms-clarity warehouse status
```

Live API fetches require explicit client authorization and a reviewed call budget. Site, tracking, advertising, Slack, scheduler, and production mutations always require separate approval.
