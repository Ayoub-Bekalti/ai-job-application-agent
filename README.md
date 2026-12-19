<div align="center">

# CareerFlow · AI Job Application Agent

**A review-first recruitment automation system built with n8n, Python, PostgreSQL, and optional local AI.**

![CI](https://img.shields.io/badge/CI-GitHub%20Actions-2088FF?logo=githubactions)
![n8n](https://img.shields.io/badge/n8n-workflows-EA4B71?logo=n8n&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)

</div>

CareerFlow turns permitted job listings into a ranked review queue, produces a keyword-prioritized, selectable-text PDF CV and a job-specific cover letter, and dispatches approved applications through Gmail. It never mass-applies or fabricates candidate qualifications. Demo mode is entirely synthetic and cannot send email.

![System architecture](docs/architecture.svg)

## Features

| Capability | Implementation |
|---|---|
| Discovery | Synthetic fixture, official [Remotive public API](https://remotive.com/api/remote-jobs), authenticated manual intake |
| Matching | Deterministic skill overlap; optional local Ollama semantic embeddings |
| Material generation | Grounded cover-letter template; ATS-friendly text PDF |
| Human gate | Individual approval binds the reviewed candidate snapshot and application; verified recipient required |
| Gmail | OAuth2 refresh token; multipart MIME attachment; no blind retries after ambiguous delivery |
| Tracking | PostgreSQL states and event log, cross-source URL deduplication, follow-up queue |
| Dashboard | Zero-build local HTML dashboard with live metrics, CV download and explicit review |
| n8n | Four modular exports for discovery, follow-ups, monitoring, and manual approved dispatch |

## Quick start (Docker)

```bash
cp .env.example .env
# Set APP_TOKEN, POSTGRES_PASSWORD and N8N_ENCRYPTION_KEY to random hex strings.
# Use hex passwords to avoid URI-escaping issues in DATABASE_URL.
python -c 'import secrets; print(secrets.token_hex(32))'
# Repeat for all three secrets, then edit .env.
docker compose up -d --build --wait db api
# First run only: import while the n8n server is stopped.
docker compose run --rm --no-deps --entrypoint n8n n8n import:workflow --separate --input=/workflows
docker compose up -d --wait --wait-timeout 180 n8n
```

Open the API dashboard at http://localhost:8000. Enter your APP_TOKEN, click **Discover jobs**, and inspect the first job. Approve or reject demo materials, download the CV, and see updated metrics. Open http://localhost:5678 to create an n8n owner account locally, inspect the imported workflows, and run discovery manually. All exports are inactive by default. Activate only the schedules you need.

> n8n is fair-code licensed, not OSI open-source. This application's own code is MIT. Compose pins the official stable 3.6.8 release; override N8N_VERSION if deploying a different verified compatible image.

## Live dashboard

![Actual local demo dashboard showing reviewed synthetic jobs](docs/dashboard.png)

## Workflow map

![Generated workflow diagram](docs/workflow-map.svg)

The workflow diagram is generated directly from the exported n8n nodes and edges; it is **not a screenshot of the editor**. See [capture guide](docs/SCREENSHOTS.md) to reproduce an actual dashboard or n8n editor screenshot.

| File | Trigger | Action |
|---|---|---|
| 01-discovery.json | Manual / 6 hours | Ingest, score, render letter, deduplicate |
| 02-followups.json | Manual / daily | Retrieve sent applications due for a follow-up |
| 03-monitoring.json | Manual | View database state totals |
| 04-approved-dispatch.json | Manual, job ID | Send only a previously approved job; no retry |

## Real integrations (optional)

* **Remotive:** set JOB_SOURCE=remotive. Results are attributed and retain original source links; respect provider [API terms](https://remotive.com/remote-jobs/api). Requests are limited to one run every six hours, including failed attempts. No scraping or application form automation.
* **Ollama:** install on host, run `ollama pull nomic-embed-text`, expose Ollama to the Docker host interface only, set MATCH_MODE=ollama. Embeddings compute semantic similarity (60%) plus lexical skill overlap (40%). Local AI is not required for demo mode. No LLM output can control side effects.
* **Gmail:** enable the Gmail API, create your own desktop OAuth client and obtain a refresh token with `https://www.googleapis.com/auth/gmail.send`. Never commit credentials. Set GMAIL_ENABLED=true only after replacing the synthetic candidate locally and independently verifying each employer recipient. Human review and a distinct dispatch remain mandatory. See [operations guide](docs/OPERATIONS.md).
* **Private candidate profile:** copy data/candidate.json to private/candidate.json and edit locally. Change the Compose volume source to ./private/candidate.json. Never commit your own CV or application data.

## API and implementation

FastAPI provides OpenAPI docs at http://localhost:8000/docs. Authenticate every pipeline request with X-App-Token. See [API guide](docs/API.md), [technical notes](docs/TECHNICAL.md), [troubleshooting](docs/OPERATIONS.md), and [testing evidence](docs/TESTING.md). The dashboard is local-only; do not expose the unmodified stack to the public internet.

## Development

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m unittest discover -s tests -v
python scripts/generate_workflows.py
python scripts/generate_diagrams.py
APP_TOKEN=local-dev SQLITE_PATH=/tmp/careerflow.db uvicorn app.main:app
```

Unit/API tests use isolated SQLite. CI additionally runs PostgreSQL through Compose, verifies n8n imports, and executes the discovery workflow. The live external integrations require local credentials or separately installed model; no real recruiter messages are sent in tests.

## License

MIT. This is a portfolio reference implementation, not a hosted commercial service or a promise of job selection or ATS ranking.

### Workflow visualization

![Workflow topology rendered directly from the importable workflow JSON](docs/workflow-topology.png)

This screenshot is from a documentation viewer generated from actual node positions and connections, not the n8n editor. Reproduce it with `python scripts/capture_workflows.py` after installing Playwright and Chromium.

[Build verification evidence](docs/verification.md)

### Native n8n editor preview

![Imported workflow in the local n8n editor](docs/n8n-editor.png)

Actual capture from an isolated n8n 2.49.9 instance after importing this repository’s workflow. No external credentials or personal data were loaded. Compose targets 3.6.8; see verification notes.
