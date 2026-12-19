# REST API

Base http://localhost:8000. All except /, /health and OpenAPI documentation require `X-App-Token: <APP_TOKEN>`. All responses JSON except PDF and dashboard.

| Method | Path | Semantics |
|---|---|---|
| GET | /health | Readiness including DB |
| POST | /discover | Configured discovery adapter, returns inserted IDs |
| POST | /jobs | Ingest one normalized vacancy |
| GET | /jobs | Rank and state summary |
| GET | /jobs/{id} | Review snapshot including candidate and letter |
| GET | /jobs/{id}/cv | PDF rendering of immutable snapshot |
| POST | /jobs/{id}/review | Approve or reject with review_hash; optional verified recipient |
| POST | /jobs/{id}/send | Claim approved record, dispatch once |
| GET | /followups | Sent ≥ 7 days ago, no completed follow-up |
| POST | /jobs/{id}/followup-done | Operator confirms manual follow-up |
| POST | /jobs/{id}/outcome | Record replied/interview/closed/rejected_by_employer outcome |
| GET | /metrics | State counts and event count |

```bash
export APP_TOKEN='your-local-token'
curl -s -X POST http://localhost:8000/discover -H "X-App-Token: $APP_TOKEN"
curl -s http://localhost:8000/jobs -H "X-App-Token: $APP_TOKEN"
```

A normalized input is one object from data/jobs.json. Example review body:

```json
{"review_hash":"copy exact review_hash from GET /jobs/{id}","approve":true,"recipient":"verified-employer-address@example.com"}
```

Errors: 400 invalid configuration/state input; 401 failed authentication; 403 disabled sending or demo recipient; 404 unknown record; 409 stale review or invalid transition; 422 malformed input; 502 provider outage or uncertain delivery. A 502 from /send cannot be retried; inspect Gmail Sent before reconciliation.

The follow-up endpoint is a read-only queue. Record actions manually rather than automatically emailing a recruiter.
