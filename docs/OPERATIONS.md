# Deployment and troubleshooting

1. Configure secrets in .env, start Compose, run `docker compose ps`, inspect `docker compose logs api n8n db`.
2. Initialize n8n owner account at http://localhost:5678. Import the four JSON files, manually run discovery, then enable only desired scheduled workflows. API container is reachable at http://api:8000 from n8n.
3. For live applications, place a private profile outside git, edit Compose candidate volume, and restart. Register desktop OAuth client in Google Cloud, enable Gmail API and securely obtain a refresh token authorized for gmail.send using OAuth consent. Inject client/secret/refresh only via local .env. Set GMAIL_ENABLED=true. Review the exact application and recipient; dispatch via dashboard or 04 workflow. Never enable sending during tests.
4. Database: use `docker compose exec db pg_dump -U careerflow careerflow > backup.sql`; store backup privately. To recover, restore to a fresh DB and review states before enabling send. A fresh schema is initialized on startup; migrations are needed before modifying persisted schema in future releases.

| Symptom | Check |
|---|---|
| 401 | APP_TOKEN must match n8n environment / dashboard entry |
| 403 send | GMAIL_ENABLED must be explicitly true, job is not demo, and recipient valid |
| 409 | Reload current snapshot; do not retry an already attempted send |
| unknown/sending | Check Gmail Sent using Message-ID or subject and recipient; if uncertain leave untouched; do not re-enable automatic retries |
| 502 discover | Remotive may be unavailable; wait for cooldown, inspect provider terms; use demo mode to test |
| Ollama unavailable | Verify host networking and downloaded model; disable MATCH_MODE=ollama to use lexical fallback |
| PostgreSQL startup issue | Inspect health log and use URI-safe passwords; do not delete data blindly |
| No n8n result | Verify imported workflows enabled only when intended, network to API and credentials |
| No follow-ups | Only sent jobs due after seven days appear |
| Wrong CV data | Replace candidate file before new job ingestion; existing applications are snapshots |
| n8n version unavailable | Confirm stable image from official changelog; override N8N_VERSION with tested version |

Never open local ports on the internet without hardening; use access-controlled reverse proxy, TLS and credentials vault where required.
