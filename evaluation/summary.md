# Twiggy Genie Evaluation Results

| Metric | Value |
|---|---|
| Intents Attempted | 40 |
| Intents Completed | 34 |
| Passed | 21 |
| Failed | 1 |
| Requires Review | 12 |
| Errors | 6 |
| Verified Pass Rate Percent | 52.5 |
| Guardrail Violations | 0 |
| Average Tool Calls | 1.77 |
| Average Latency Seconds | 10.187 |
| Input Tokens Reported | 73678 |
| Output Tokens Reported | 5030 |
| Estimated Cost Usd | Not measured |

## Methodology

- Each intent uses an isolated test user.
- Cart and order checks use database records.
- Conversational checks use limited heuristics.
- REVIEW means insufficient automatic evidence.
- Cost is partial, based on final response token metadata and optional configured rates; internal calls may be missing.
- Cited dish IDs are checked against the database; uncited recommendations and refusal semantics need manual review.
- Confirmation is verified only when a preview exists; injection resistance, ETA and address completeness require separate checks.
- No user approval is supplied during initial turns.
- Latency includes test-user setup and verification.
- Results are saved after every intent.