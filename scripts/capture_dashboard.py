"""Capture actual dashboard on a running local demo service."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright
base=Path(__file__).resolve().parents[1]
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True)
    page=browser.new_page(viewport={"width":1360,"height":1000},device_scale_factor=1)
    page.goto(os.getenv("DEMO_URL","http://127.0.0.1:8000"))
    page.locator("#token").fill(os.environ["APP_TOKEN"])
    page.locator("#discover").click()
    page.wait_for_selector("#jobs tr")
    page.locator("#jobs button").first.click()
    page.wait_for_selector("#detail",state="visible")
    page.locator("#token").fill("")
    page.screenshot(path=str(base/"docs/dashboard.png"),full_page=True)
    print("Saved real dashboard screenshot")
    browser.close()
