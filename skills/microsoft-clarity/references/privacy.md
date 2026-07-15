# Privacy and client isolation

Clarity session data can contain identifying or commercially sensitive context even when page text and inputs are masked.

## Never commit

- API tokens or database credentials
- raw API responses
- recording IDs or replay URLs
- client domains, project IDs, channel IDs, or internal paths
- generated client reports, heatmaps, screenshots, clips, or database dumps

Store client values in the owner-only CLI config, environment, an ignored `clients/` directory, or the consuming client workspace.

## Reporting

- Use aggregate counts and anonymized page groups.
- Share replay links only with authorized client operators.
- Avoid IPs, emails, order values, user IDs, and query strings that may identify a visitor.
- Redact private URLs before placing examples in issues or pull requests.
- Keep raw payload retention aligned with the client's privacy policy and data-processing agreement.

## Mutations

Clarity analysis is read-only. Site, tracking, experiment, advertising, scheduler, and external-message changes require separate human approval.
