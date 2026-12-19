# Reproduce actual screenshots

The diagram is generated from workflow JSON, not a fabricated editor screenshot.

1. Launch stack and initialize n8n owner.
2. Open dashboard, connect, run Discover jobs, Inspect top result. Take a screenshot of this synthetic dataset only.
3. In the n8n editor open CareerFlow · Discover jobs. Zoom to fit, execute manual trigger, inspect result. Capture the canvas; hide any execution data containing private information.
4. Repeat for manual approved dispatch with demo job: the application service rejects it safely. Do not capture credentials.

An automated dashboard capture script is supplied in scripts/capture_dashboard.py. It requires Python Playwright, a browser installation, and running demo service.
