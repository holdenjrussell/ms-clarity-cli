# Evidence-backed CRO workflow

## Aggregate first

Start with page, device, traffic source, campaign, browser, operating system, and geography. Look for repeated friction signals:

- rage clicks
- dead clicks
- quick backs
- JavaScript errors
- low scroll depth
- low engagement on paid landing pages
- high click activity without purchase completion

## Sample recordings by problem bucket

Do not ask an agent to watch all recordings. Select focused samples after an aggregate pattern appears:

- mobile product-page sessions with rage or dead clicks
- cart or checkout exits without purchase
- JavaScript-error sessions grouped by URL and browser
- paid landing-page sessions with low engagement or quick backs

Open a small representative set. Record the page group, device/browser, visible symptom, evidence count, and likely impact. Keep observed behavior separate from the inferred cause.

## Heatmaps

- Use CSV exports for coordinate and count analysis.
- Use PNG exports for visual density review.
- Capture the page URL group, date range, device, and active filters with every export.
- Never infer a broad conclusion from a heatmap screenshot without filter context.

## Recommendations

Every recommendation should state:

```text
Finding:
Evidence:
Affected surface:
Likely cause:
Fix/test:
Priority:
Replay links:
```

One recording is an anecdote unless it proves a hard bug. A repeated pattern can justify a fix or experiment only after a replay or visual check confirms what the event timeline implies.
