"""Open the Streamlit app in a headless browser so Streamlit Community Cloud doesn't put it to sleep.
If it is already asleep, press the "Yes, get this app back up!" button and wait until it starts."""
import os
import re
import sys

from playwright.sync_api import sync_playwright

URL = os.environ.get("APP_URL", "").strip()
if not URL:
    sys.exit("APP_URL is not set")

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    page.goto(URL, wait_until="domcontentloaded", timeout=90_000)
    page.wait_for_timeout(8_000)
    wake = page.get_by_role("button", name=re.compile("get this app back up", re.I))
    if wake.count():
        print("App was asleep - waking it up")
        wake.first.click()
        page.wait_for_timeout(90_000)
    else:
        print("App is awake")
        page.wait_for_timeout(15_000)
    browser.close()
