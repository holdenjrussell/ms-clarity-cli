# MCP and runtime setup

## Prerequisites

- Python 3.10 or newer
- A currently supported Node.js release with `npx`
- The `ms-clarity` CLI installed from this repository
- A Microsoft Clarity project Data Export API token

Generate the token in Microsoft Clarity under Settings, Data Export, Generate new API token. Enter it only through the hidden `ms-clarity configure` prompt or standard input.

Primary source: [Microsoft Clarity MCP Server](https://learn.microsoft.com/en-us/clarity/third-party-integrations/clarity-mcp-server).

## Configure locally

```bash
ms-clarity configure
ms-clarity doctor
ms-clarity mcp-check
```

The default config path is `${XDG_CONFIG_HOME:-~/.config}/ms-clarity/config.env`. Override it with `MS_CLARITY_CONFIG` or the CLI `--config` option. The file is written with owner-only permissions.

## Generate runtime snippets

```bash
ms-clarity agent-config codex
ms-clarity agent-config hermes
ms-clarity agent-config claude-desktop
```

These snippets call `ms-clarity mcp`. They never contain the token. Add the snippet to the runtime config, restart the runtime, then test discovery.

Typical checks:

```bash
codex mcp list
hermes mcp test clarity
```

The server should expose analytics, session recording, and documentation tools. Tool discovery does not require a live analytics export call.

## Troubleshooting

- `token missing`: rerun `ms-clarity configure` and restart the agent runtime.
- `npx not found`: install a supported Node.js release and rerun `ms-clarity doctor`.
- MCP starts outside the intended client: verify `MS_CLARITY_CONFIG` and the config path shown by `ms-clarity config show`.
- Do not put `--clarity_api_token=...` in a tracked MCP config. Use the wrapper.
