# New client setup

This guide takes a clean machine or agent workspace from clone to a verified Microsoft Clarity integration without copying another client's data or configuration.

## 1. Read and validate

```bash
git clone https://github.com/holdenjrussell/ms-clarity-cli.git
cd ms-clarity-cli
cat AGENTS.md
./scripts/validate-repo.sh
./scripts/bootstrap.sh --dry-run
```

Do not add a token until the repository validation passes.

## 2. Install the CLI and skill

Choose the agent runtimes present on the machine:

```bash
./scripts/bootstrap.sh --target codex --target hermes
```

Use `--target claude` when Claude Code should receive a copied skill. The installer backs up an existing target before replacement.

Ensure the tool install directory is on `PATH`, then verify:

```bash
ms-clarity --version
```

## 3. Prepare PostgreSQL

Use an existing client database or the optional local Compose service. For Compose:

```bash
cp .env.example .env
```

Replace the example PostgreSQL password, then run:

```bash
docker compose up -d postgres
docker compose ps
```

Do not commit `.env`.

## 4. Create a Clarity token

In the intended Microsoft Clarity project:

1. Open Settings.
2. Open Data Export.
3. Generate a new API token with a client-specific label.
4. Keep the token in a password manager until the hidden prompt requests it.

Never paste it into chat, a GitHub issue, tracked config, or a command-line argument.

## 5. Configure locally

```bash
ms-clarity configure
```

Enter the client label, PostgreSQL URL, schema, and token. The command writes an owner-only config outside the clone.

```bash
ms-clarity config show
ms-clarity doctor
```

The output must say the token is configured without showing it. A database URL with a password must be redacted.

## 6. Initialize and verify the warehouse

```bash
ms-clarity warehouse init
ms-clarity warehouse init
ms-clarity warehouse status
```

Running initialization twice proves it is safe to repeat. Status should report `initialized: true`.

## 7. Configure the MCP runtime

Generate the snippet for each runtime:

```bash
ms-clarity agent-config codex
ms-clarity agent-config hermes
ms-clarity agent-config claude-desktop
```

Add the relevant snippet to that runtime's local MCP config, restart the runtime, and run its MCP discovery check. The runtime must call `ms-clarity mcp`; do not embed the token.

Verify the package wrapper directly without consuming Clarity data quota:

```bash
ms-clarity mcp-check
```

## 8. Review the first live call

Check the local budget before fetching:

```bash
ms-clarity warehouse status
```

Start with one focused aggregate call only when live verification is authorized:

```bash
ms-clarity warehouse fetch-insights --num-days 1 --dimension URL --max-calls 1
```

Then verify the raw and modeled row counts in `ms-clarity warehouse status`. Do not run the full nine-call backfill just to prove installation.

## 9. Client-local operating context

Keep the client's schedule, reporting destination, project notes, domains, and retention rules in the client workspace. If scheduling is approved, start from `examples/daily-sync.sh` and `docs/SCHEDULING.md`.
