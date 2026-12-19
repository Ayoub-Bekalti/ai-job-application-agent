# Verification report

Executed locally: eight FastAPI TestClient tests using an isolated SQLite database. They cover authentication, ranking, candidate snapshots, PDF bytes, deduplication, review hash, duplicate approval prevention, prohibited demo deliveries, mocked successful Gmail delivery, mocked uncertain delivery/no retry, follow-up timing, outcome tracking, mocked Remotive and Ollama adapters, tracking-parameter deduplication and workflow JSON connection integrity.

Docker is absent in the authoring environment, and browser chromium's executable is absent. The n8n 3.6.8 runtime, PostgreSQL integration and workflow import/execute are therefore **not yet locally verified**; the CI Compose test takes this step on a Docker-enabled runner. The official changelog lists stable 3.6.8 and Docker Hub tag exists; npm stable dist-tag differs. The n8n version is pinned to official Docker stable. The real Remotive, Ollama, and Gmail API integrations have not been tested end-to-end with live provider credentials/models. No external email was sent. The diagrams are generated, not screenshots.

Run `python -m unittest discover -s tests -v` and `docker compose up -d --build --wait` to reproduce. See CI workflow for live Compose import and manual execution.
