#!/usr/bin/env python3
"""Render tools/og.html to og-image.png (1200x630). Needs Playwright with Chromium."""
import os
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1200, "height": 630})
    pg.goto("file://" + os.path.join(ROOT, "tools", "og.html"), wait_until="networkidle")
    pg.wait_for_timeout(300)
    pg.screenshot(path=os.path.join(ROOT, "og-image.png"))
    b.close()
print("wrote og-image.png")
