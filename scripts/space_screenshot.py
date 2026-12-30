#!/usr/bin/env python3
"""What this is: the phone-width screenshot of the space page on its sample data.
Why it exists: the README shows the page without using anyone's real answers.
How to use it: python3 scripts/space_screenshot.py [OUT]
Next step: open OUT and check the "Test data" label is visible.
"""
from __future__ import annotations

import functools
import http.server
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "visual" / "space-sample.png"
URL = "/space/page/index.html?test=1"
NODE = r"""
const pw = [process.env.PLAYWRIGHT_PATH, "playwright"].filter(Boolean)
  .map((name) => { try { return require(name); } catch { return null; } })
  .find(Boolean);
if (!pw) throw new Error("Install Playwright first: npm install -g playwright && npx playwright install chromium");
(async () => {
  const [url, out] = process.argv.slice(1);
  const browser = await pw.chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1,
      isMobile: true, hasTouch: true });
    await page.goto(url, { waitUntil: "networkidle" });
    await page.evaluate(() => document.fonts.ready);
    await page.waitForSelector("#sample:not([hidden])");
    const label = (await page.locator("#sample").innerText()).trim();
    if (label !== "Test data") throw new Error(`Expected the Test data label, saw: ${label}`);
    await page.waitForFunction(() => [...document.images].every((img) => img.complete && img.naturalWidth > 0));
    await page.waitForTimeout(300);
    await page.screenshot({ path: out });
  } finally {
    await browser.close();
  }
})().catch((err) => { console.error(err.message); process.exit(1); });
"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass


def main() -> int:
    out = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else OUT
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        subprocess.run(["node", "-e", NODE, f"http://127.0.0.1:{port}{URL}", str(out)],
                       check=True, env=os.environ)
    finally:
        server.shutdown()
        server.server_close()
    size = out.stat().st_size
    if size >= 200_000:
        raise SystemExit(f"REFUSED: {out} is {size} bytes; the README picture must stay under 200 KB.")
    print(json.dumps({"ok": True, "path": str(out.relative_to(ROOT)) if out.is_relative_to(ROOT) else str(out),
                      "width": 390, "height": 844, "bytes": size}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
