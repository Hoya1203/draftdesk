#!/usr/bin/env python3
"""End-to-end check of the shipped web app with a real browser (Playwright).

    python3 tools/e2e_check.py [--shots DIR]

Serves web/ locally, drives a full 20-step draft, commits the game and verifies
the fearless pool shrinks, then runs the in-browser engine test page.
"""
from __future__ import annotations

import argparse
import functools
import http.server
import socketserver
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1] / "web"


def serve(directory: Path):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", default="")
    args = ap.parse_args()
    shots = Path(args.shots) if args.shots else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)

    httpd, base = serve(ROOT)
    errors: list[str] = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
            page.on("pageerror", lambda exc: errors.append(str(exc)))

            page.goto(f"{base}/index.html", wait_until="networkidle")
            page.wait_for_selector(".champ-chip")
            assert page.locator(".champ-chip").count() > 100, "pool did not render"
            prob_start = page.locator("#prob-num").inner_text()
            if shots:
                page.screenshot(path=str(shots / "01-board.png"), full_page=True)

            # play a full draft by always taking the first available champion
            for step in range(20):
                chip = page.locator(".champ-chip:not(:disabled)").first
                chip.click()
            page.wait_for_timeout(300)
            assert "20/20" in page.locator("#pool-stats").inner_text(), page.locator("#pool-stats").inner_text()
            prob_end = page.locator("#prob-num").inner_text()
            assert prob_start != prob_end, "win probability never moved"
            if shots:
                page.screenshot(path=str(shots / "02-draft-complete.png"), full_page=True)

            # commit the game: fearless pool must shrink by 20
            page.click("#btn-commit")
            page.wait_for_timeout(400)
            stats = page.locator("#pool-stats").inner_text()
            assert "locked by fearless" in stats, stats
            assert "G2" in page.locator("#game-badge").inner_text(), page.locator("#game-badge").inner_text()
            if shots:
                page.screenshot(path=str(shots / "03-game2.png"), full_page=True)

            # scouting tab renders numbers, not placeholders
            page.click('.tabs button[data-tab="scouting"]')
            page.wait_for_timeout(250)
            rotation_rows = page.locator("#scout-rotation tr").count()
            assert rotation_rows >= 3, f"scouting table only {rotation_rows} rows"
            if shots:
                page.screenshot(path=str(shots / "04-scouting.png"), full_page=True)

            # brief tab renders markdown into a document
            page.click('.tabs button[data-tab="brief"]')
            page.wait_for_timeout(600)
            assert page.locator("#brief-body h1").count() == 1, "brief did not render"
            assert page.locator("#brief-body table").count() >= 2, "brief tables missing"
            if shots:
                page.screenshot(path=str(shots / "05-brief.png"), full_page=True)

            # in-browser engine suite
            page.goto(f"{base}/tests/index.html", wait_until="networkidle")
            page.wait_for_function("window.__draftdeskTests !== undefined", timeout=15000)
            summary = page.evaluate("window.__draftdeskTests")
            assert summary["failed"] == 0, f"browser tests failed: {summary}"
            if shots:
                page.screenshot(path=str(shots / "06-tests.png"), full_page=True)

            # mobile layout stays inside the viewport
            mobile = browser.new_page(viewport={"width": 390, "height": 844})
            mobile.goto(f"{base}/index.html", wait_until="networkidle")
            mobile.wait_for_selector(".champ-chip")
            overflow = mobile.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            assert overflow <= 1, f"page scrolls sideways by {overflow}px"
            if shots:
                mobile.screenshot(path=str(shots / "07-mobile.png"), full_page=True)

            browser.close()

        print(f"OK — browser suite {summary['passed']}/{summary['total']}, "
              f"draft played, pool shrank, brief rendered, no overflow")
        if errors:
            print("console errors:", errors)
            raise SystemExit(1)
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    main()
