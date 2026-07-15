# Architecture and portability

## Layers

1. `src/ms_clarity_cli`: generic configuration, MCP launcher, warehouse, diagnostics, and reporting.
2. `skills/microsoft-clarity`: concise agent workflow plus on-demand references and wrappers.
3. `scripts`: installation, validation, public-safety scanning, and clean-home smoke tests.
4. Client workspace: credentials, database URL, domains, schedules, reports, private evidence, and brand-specific instructions.

The repository owns layers one through three. Layer four must never be committed here.

## Data flow

```text
Clarity token in owner-only config
  -> ms-clarity MCP or warehouse request
  -> reserved raw api_responses row
  -> Microsoft Clarity API
  -> completed raw payload
  -> metric_rows or recording_samples
  -> aggregate analysis or local Markdown report
```

The raw row is reserved before the network call. This makes a crashed or timed-out attempt visible to local budget accounting.

## Concurrency and idempotency

- Schema and table initialization use `IF NOT EXISTS` and are safe to repeat.
- Live fetches hold a PostgreSQL advisory lock scoped to the database and schema.
- A concurrent live fetch fails closed instead of spending the same project budget twice.
- Raw responses are immutable snapshots. Modeled rows belong to their source response and cascade only if that raw response is intentionally removed.
- Generated reports are atomically replaced.

## Configuration precedence

Environment variables override the local config file. The config path is selected in this order:

1. CLI `--config`
2. `MS_CLARITY_CONFIG`
3. `${XDG_CONFIG_HOME}/ms-clarity/config.env`
4. `~/.config/ms-clarity/config.env`

## External dependencies

- Python 3.10 or newer
- PostgreSQL
- `psycopg` 3
- A currently supported Node.js release with `npx`
- `@microsoft/clarity-mcp-server` 2.0.1, the current upstream release at packaging time

Primary references:

- [Microsoft Clarity MCP Server](https://learn.microsoft.com/en-us/clarity/third-party-integrations/clarity-mcp-server)
- [Microsoft Clarity Data Export API](https://learn.microsoft.com/en-us/clarity/setup-and-installation/clarity-data-export-api)
- [Microsoft Clarity MCP source](https://github.com/microsoft/clarity-mcp-server)
