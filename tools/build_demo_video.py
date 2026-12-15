#!/usr/bin/env python3
"""Build the three-minute demo video: narration (TTS) + a real browser session.

    python3 tools/build_demo_video.py --out /workspace/downloads/draftdesk-demo.mp4

Requires: playwright (chromium), ffmpeg, edge-tts on PATH.
The recording drives the deployed or local app; pass --url to choose.
"""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import shutil
import socketserver
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
VOICE = "en-US-AndrewMultilingualNeural"

SECTIONS = [
    {
        "name": "intro",
        "text": (
            "Every League of Legends series starts with a spreadsheet problem. Three sheets: "
            "last week's pick and ban notes, a champion pool for every player, and a fearless "
            "tracker that breaks the moment the series goes to game four. DraftDesk replaces "
            "all three with one board."
        ),
    },
    {
        "name": "scouting",
        "text": (
            "This is the opponent report. Thirty games, eight series, and every number carries "
            "its sample size. Their first rotation is where a ban lands hardest: Ashe and "
            "Nocturne open most of their drafts. And here is the fearless tax. Average comfort "
            "on their own picks falls from zero point eight four in game one to zero point six "
            "two by game three. That is the game to make the draft long."
        ),
    },
    {
        "name": "banvalue",
        "text": (
            "So what do we ban? Not who is strong. What removes a draft. DraftDesk rebuilds "
            "their most likely pick for every role, deletes the candidate champion, and scores "
            "both drafts with the model. And because hard fearless keeps a game one ban out for "
            "the whole series, it prices the ban across all three games. Lissandra: plus five "
            "point six percent for us, and they fall back to Talon, fourteen comfort points "
            "below. It reports the bans that help them too, because a tool that hides those is "
            "worse than a spreadsheet."
        ),
    },
    {
        "name": "draft",
        "text": (
            "The board runs the professional order: six bans, six picks, four bans, four picks. "
            "Champions used in earlier games are locked automatically. Watch the probability. "
            "We ban Lissandra, and it moves. Their answer: Maokai. Our first pick, Sejuani. "
            "Every click updates the gauge, and the breakdown says why: champion strength, "
            "composition, matchups. Not a black box."
        ),
    },
    {
        "name": "nextgame",
        "text": (
            "Lock the game, and the series state updates. One hundred twenty champions become "
            "one hundred. Game two opens with their bans already gone, and the pool counter, "
            "the recommendations and the brief all follow it."
        ),
    },
    {
        "name": "brief",
        "text": (
            "Before the match, the same pipeline writes the brief: openers, pool pressure, the "
            "bans that cost them, macro signature, and a draft plan you can copy, print, or "
            "paste into the team channel. Thirty seven Python tests, seventeen engine tests in "
            "the browser, and an end-to-end run that plays a complete draft. DraftDesk, built "
            "with JetBrains PyCharm for the Cloud9 x JetBrains hackathon."
        ),
    },
]

CURSOR_JS = """
() => {
  const dot = document.createElement('div');
  dot.id = '__cursor';
  dot.style.cssText = 'position:fixed;z-index:99999;width:14px;height:14px;border-radius:50%;' +
    'background:rgba(53,224,161,.9);box-shadow:0 0 0 2px rgba(53,224,161,.25),0 0 12px rgba(53,224,161,.6);' +
    'pointer-events:none;transform:translate(-50%,-50%);transition:width .08s,height .08s';
  document.body.appendChild(dot);
  window.addEventListener('mousemove', (e) => { dot.style.left = e.clientX + 'px'; dot.style.top = e.clientY + 'px'; });
  window.addEventListener('mousedown', (e) => {
    const r = document.createElement('div');
    r.style.cssText = 'position:fixed;z-index:99998;width:16px;height:16px;border-radius:50%;' +
      'border:2px solid rgba(53,224,161,.8);pointer-events:none;transform:translate(-50%,-50%);' +
      `left:${e.clientX}px;top:${e.clientY}px;transition:all .45s ease-out`;
    document.body.appendChild(r);
    requestAnimationFrame(() => { r.style.width = '54px'; r.style.height = '54px'; r.style.opacity = '0'; });
    setTimeout(() => r.remove(), 500);
  });
}
"""


def tts(text: str, out: Path) -> float:
    last = None
    for attempt in range(4):
        result = subprocess.run(["edge-tts", "--voice", VOICE, "--text", text, "--write-media", str(out)],
                                capture_output=True, text=True)
        if result.returncode == 0 and out.exists() and out.stat().st_size > 2000:
            break
        last = result
        time.sleep(2 + attempt * 2)
    else:
        raise RuntimeError(f"edge-tts failed: {getattr(last, 'stderr', '')[:400]}")
    probe = subprocess.run(["ffprobe", "-v", "quiet", "-show_entries", "format=duration", "-of", "json", str(out)],
                           check=True, capture_output=True, text=True)
    return float(json.loads(probe.stdout)["format"]["duration"])


def serve(directory: Path):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


def glide(page, x: float, y: float, steps: int = 18):
    page.mouse.move(x, y, steps=steps)


def center(page, selector: str) -> tuple[float, float]:
    box = page.locator(selector).first.bounding_box()
    if not box:
        return 720, 400
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/workspace/downloads/draftdesk-demo.mp4")
    ap.add_argument("--url", default="")
    ap.add_argument("--work", default="/tmp/draftdesk-video")
    ap.add_argument("--stage", default="all", choices=["all", "tts", "record", "assemble"])
    args = ap.parse_args()

    work = Path(args.work)
    audio_dir = work / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    durations = []
    if args.stage in ("all", "tts"):
        for section in SECTIONS:
            path = audio_dir / f"{section['name']}.mp3"
            durations.append(tts(section["text"], path) + 1.4)   # a little air per section
        (work / "durations.json").write_text(json.dumps(durations))
        print(f"narration total {sum(durations):.1f}s across {len(SECTIONS)} sections")
        if args.stage == "tts":
            return
    else:
        durations = json.loads((work / "durations.json").read_text())

    if args.stage == "assemble":
        assemble(work, audio_dir, args.out)
        return

    httpd, base = serve(ROOT / "web") if not args.url else (None, args.url)
    video_dir = work / "video"
    video_dir.mkdir()

    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(
            viewport={"width": 1440, "height": 900},
            record_video_dir=str(video_dir),
            record_video_size={"width": 1440, "height": 900},
            device_scale_factor=1,
        )
        page = context.new_page()
        page.goto(f"{base}/index.html", wait_until="networkidle")
        page.wait_for_selector(".champ-chip")
        page.evaluate(CURSOR_JS)

        marks = []

        def sleep_until(end: float):
            remaining = end - time.monotonic()
            if remaining > 0:
                page.wait_for_timeout(int(remaining * 1000))

        def section(i: int):
            return time.monotonic() + durations[i]

        t0 = time.monotonic()
        # ---------------- 1. intro: the board
        end = section(0)
        glide(page, 400, 300)
        page.wait_for_timeout(900)
        glide(page, 760, 250)
        page.wait_for_timeout(1200)
        glide(page, 1180, 180)          # the probability card
        page.wait_for_timeout(1400)
        glide(page, 700, 620)
        sleep_until(end)

        # ---------------- 2th scouting
        end = section(1)
        page.click('.tabs button[data-tab="scouting"]')
        page.wait_for_timeout(700)
        glide(page, 300, 300)
        page.wait_for_timeout(1800)
        glide(page, *center(page, "#scout-rotation"))
        page.wait_for_timeout(2000)
        page.mouse.wheel(0, 380)
        page.wait_for_timeout(1500)
        glide(page, *center(page, "#scout-pressure"))
        page.wait_for_timeout(2200)
        glide(page, *center(page, "#scout-bans"))
        sleep_until(end)

        # ---------------- 3. ban value
        end = section(2)
        page.click('.tabs button[data-tab="draft"]')
        page.evaluate("window.scrollTo(0,0)")
        page.wait_for_timeout(700)
        glide(page, *center(page, ".reco-item"))
        page.wait_for_timeout(3200)
        glide(page, 1210, 420)
        page.wait_for_timeout(1800)
        glide(page, *center(page, ".reco-item"))
        sleep_until(end)

        # ---------------- 4. live draft: 6 bans, then picks
        end = section(3)
        page.click(".reco-item")                      # our ban 1: their top pick
        page.wait_for_timeout(1400)
        for name, pause in [("Nocturne", 1100), ("Urgot", 1300), ("Maokai", 1100),
                            ("Talon", 1300), ("Blitzcrank", 1100)]:
            page.click(f".champ-chip:has-text('{name}')")
            page.wait_for_timeout(pause)
        # picks start on blue (us)
        page.click(".champ-chip:has-text('Sejuani')")
        page.wait_for_timeout(1500)
        page.click(".champ-chip:has-text('Ashe')")
        page.wait_for_timeout(1400)
        glide(page, 1130, 380)
        page.wait_for_timeout(2000)
        sleep_until(end)

        # ---------------- 5. finish the draft and lock the game
        end = section(4)
        for _ in range(14):
            page.locator(".champ-chip:not(:disabled)").first.click()
            page.wait_for_timeout(140)
        page.wait_for_timeout(700)
        glide(page, *center(page, "#btn-commit"))
        page.click("#btn-commit")
        page.wait_for_timeout(1800)
        page.evaluate("window.scrollTo(0,0)")
        page.wait_for_timeout(1400)
        sleep_until(end)

        # ---------------- 6. brief + verification
        end = section(5)
        page.click('.tabs button[data-tab="brief"]')
        page.wait_for_timeout(1200)
        glide(page, 500, 320)
        page.mouse.wheel(0, 320)
        page.wait_for_timeout(2200)
        page.mouse.wheel(0, 340)
        page.wait_for_timeout(1800)
        page.goto(f"{base}/tests/", wait_until="networkidle")
        page.wait_for_function("window.__draftdeskTests !== undefined", timeout=15000)
        page.evaluate(CURSOR_JS)
        glide(page, 300, 140)
        page.wait_for_timeout(2200)
        sleep_until(end)

        video_path = page.video.path()
        context.close()
        browser.close()

    if httpd:
        httpd.shutdown()

    (work / "recorded.txt").write_text(str(video_path))
    print(f"recorded {video_path}")
    if args.stage == "record":
        return
    assemble(work, audio_dir, args.out, video_path)


def assemble(work: Path, audio_dir: Path, out: str, video_path: str | None = None) -> None:
    video_path = video_path or (work / "recorded.txt").read_text().strip()
    # ---------------- audio track
    silence_gap = work / "gap.wav"
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", "1.4",
                    str(silence_gap)], check=True, capture_output=True)
    lead = work / "lead.wav"
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", "0.4",
                    str(lead)], check=True, capture_output=True)
    parts = [lead]
    for index, section in enumerate(SECTIONS):
        wav = audio_dir / f"{section['name']}.wav"
        subprocess.run(["ffmpeg", "-y", "-i", str(audio_dir / f"{section['name']}.mp3"),
                        "-ar", "24000", "-ac", "1", str(wav)], check=True, capture_output=True)
        parts.append(wav)
        if index < len(SECTIONS) - 1:
            parts.append(silence_gap)
    listing = work / "audio_list.txt"
    listing.write_text("".join(f"file '{p}'\n" for p in parts))
    narration = work / "narration.wav"
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
                    "-ar", "24000", "-ac", "1", str(narration)], check=True, capture_output=True)

    subprocess.run([
        "ffmpeg", "-y", "-i", str(video_path), "-i", str(narration),
        "-filter_complex", "[0:v]scale=1440:900:flags=lanczos,fps=30,format=yuv420p[v]",
        "-map", "[v]", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "21",
        "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", out,
    ], check=True, capture_output=True)

    probe = subprocess.run(["ffprobe", "-v", "quiet", "-show_entries", "format=duration", "-of", "json", out],
                           check=True, capture_output=True, text=True)
    print(f"wrote {out} ({float(json.loads(probe.stdout)['format']['duration']):.1f}s)")
    shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
