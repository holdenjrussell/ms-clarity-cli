# Source parity

This repository was derived from an operational Microsoft Clarity skill and preserves its reusable capability set without carrying client-specific paths, names, schedules, database defaults, or reporting links.

| Operational capability | Portable implementation |
| --- | --- |
| Secure token helper | `ms-clarity configure` and `skills/microsoft-clarity/scripts/configure.sh` |
| MCP token wrapper | `ms-clarity mcp` and `skills/microsoft-clarity/scripts/mcp-wrapper.sh` |
| MCP discovery proof | `ms-clarity mcp-check` |
| Analytics MCP tool | Microsoft upstream `query-analytics-dashboard` tool |
| Recording MCP tool | Microsoft upstream `list-session-recordings` tool |
| Documentation MCP tool | Microsoft upstream `query-documentation-resources` tool |
| PostgreSQL initialization | `ms-clarity warehouse init` |
| Aggregate metric snapshots | `warehouse fetch-insights` |
| Focused recording samples | `warehouse fetch-recordings` |
| Combined daily workflow | `warehouse backfill` |
| Call budget status | `warehouse status` |
| Data-source note | `ms-clarity report` |
| Agent guidance | `skills/microsoft-clarity/SKILL.md` and references |
| Runtime installation | `scripts/bootstrap.sh` and `scripts/install-skill.sh` |

Client-specific overlays belong in the consuming workspace. They may set the client label, database URL, schema, local report destination, schedule, and retention policy without changing the generic package.

Audit a local operational skill without copying its contents:

```bash
python scripts/audit-source-parity.py --source-skill /path/to/current/microsoft-clarity
```

The audit checks capability evidence only. It does not read credentials, query a database, call Clarity, or modify either skill.

When importing a new generic capability from an operational skill:

1. Describe the capability in this table.
2. Implement it through configuration, not a client default.
3. Add unit and clean-home coverage.
4. Run the public-safety scan.
5. Do not copy raw payloads or client examples.
