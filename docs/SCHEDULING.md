# Scheduling

Scheduling is intentionally not installed by the bootstrap script. A schedule changes a client's API usage and must be approved separately.

## Safe default

- Run once daily after the client's reporting day closes.
- Use at most nine calls so one local call remains for investigation.
- Route stdout and stderr to client-local logs.
- Alert after repeated failures.
- Do not run the same job in two schedulers.

Start from `examples/daily-sync.sh`. Set `MS_CLARITY_CONFIG` in the scheduler environment if it does not use the default config path.

Test without consuming API calls:

```bash
CLARITY_STATUS_ONLY=1 ./examples/daily-sync.sh
```

After explicit approval, run the wrapper manually once and verify `ms-clarity warehouse status` before installing it in cron, launchd, systemd, or another scheduler.
