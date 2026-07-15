# Security

Do not open a public issue containing a Microsoft Clarity token, private recording URL, API response, database credential, customer identifier, or session detail.

Before reporting a problem, reproduce it with synthetic data and run:

```bash
python scripts/scan-public-safety.py
```

Rotate any token that was committed, logged, pasted into chat, or placed in a command-line argument visible to other processes. Removing it from the latest commit is not sufficient because Git history retains it.
