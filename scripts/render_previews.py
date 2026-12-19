"""Render previews with three.js in a headless browser (no windows for the user).

Produces four images: textured straight view, textured 6-view collage, white (clay)
straight view, white collage. Framing is computed from the model's bounding box, so it
works for any size.

Usage:
    python render_previews.py ./out --model model_color.glb
    python render_previews.py ./out --model model_color.glb --browser "C:/path/chrome.exe"
"""
import argparse
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
THREE_CDN = "https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js"
BROWSER_CANDIDATES = {
    "win32": [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\Yandex\YandexBrowser\Application\browser.exe"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
        r"C:\Program Files (x86)\BraveSoftware\Brave-Browser\Application\brave.exe",
        r"C:\Program Files\Vivaldi\Application\vivaldi.exe",
        os.path.expandvars(r"%APPDATA%\Opera Software\Opera Stable\opera.exe"),
    ],
    "darwin": [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
        "/Applications/Vivaldi.app/Contents/MacOS/Vivaldi",
        "/Applications/Yandex.app/Contents/MacOS/Yandex",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
    ],
}
LINUX_NAMES = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
               "microsoft-edge", "brave-browser", "vivaldi", "opera", "yandex-browser"]


def find_browser(explicit=None):
    if explicit:
        return explicit
    if sys.platform.startswith("win"):
        for p in BROWSER_CANDIDATES["win32"]:
            if p and os.path.isfile(p):
                return p
    elif sys.platform == "darwin":
        for p in BROWSER_CANDIDATES["darwin"]:
            if os.path.isfile(p):
                return p
    else:
        for name in LINUX_NAMES:
            p = shutil.which(name)
            if p:
                return p
    return None


def free_port(start=8766):
    for port in range(start, start + 40):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("no free port")


def want_browser(explicit):
    """Resolve the browser before doing any work: a missing one is a clear error, not a hang."""
    browser = find_browser(None if explicit == "auto" else explicit)
    if not browser:
        sys.exit("No Chromium-based browser found. Pass --browser <path to chrome/edge/browser.exe>.")
    return browser


def check_cdn():
    """shots.html loads three.js from a CDN; without it every render silently waits."""
    if os.environ.get("PREVIEWS_SKIP_CDN_CHECK"):
        return
    try:
        import urllib.request
        with urllib.request.urlopen(THREE_CDN, timeout=10) as r:
            if r.status == 200:
                return
    except Exception:
        pass
    sys.exit("cannot reach the three.js CDN (jsdelivr) — previews run in a headless browser "
             "that loads three.js from it. Check the network/proxy, or set "
             "PREVIEWS_SKIP_CDN_CHECK=1 if three.js is served locally.")


def bbox(im):
    a = np.asarray(im)[:, :, 3]
    ys, xs = np.where(a > 8)
    if len(xs) == 0:
        return (0, 0, im.width, im.height)
    return (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)


def on_white(im, size):
    W, H = size
    crop = im.crop(bbox(im))
    k = min(W * 0.88 / crop.width, H * 0.87 / crop.height)
    crop = crop.resize((max(1, int(crop.width * k)), max(1, int(crop.height * k))), Image.LANCZOS)
    canvas = Image.new("RGB", size, "white")
    canvas.paste(crop, ((W - crop.width) // 2, (H - crop.height) // 2), crop)
    return canvas


def collage(images):
    boxes = [bbox(i) for i in images]
    x0 = min(b[0] for b in boxes); y0 = min(b[1] for b in boxes)
    x1 = max(b[2] for b in boxes); y1 = max(b[3] for b in boxes)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    side = max(x1 - x0, y1 - y0) * 1.12
    box = (int(cx - side / 2), int(cy - side / 2), int(cx + side / 2), int(cy + side / 2))
    tiles = [i.crop(box) for i in images]
    tw, th = tiles[0].size
    sheet = Image.new("RGB", (tw * 3, th * 2), "white")
    for n, t in enumerate(tiles[:6]):
        sheet.paste(t, ((n % 3) * tw, (n // 3) * th), t)
    return sheet.resize((2100, int(2100 * sheet.height / sheet.width)), Image.LANCZOS)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("outdir")
    ap.add_argument("--model", default="model_color.glb", help="model file inside outdir")
    ap.add_argument("--browser", default="auto", help="path to a Chromium-based browser")
    ap.add_argument("--timeout", type=int, default=240)
    ap.add_argument("--prefix", default="preview")
    ap.add_argument("--keep", action="store_true", help="keep intermediate renders")
    args = ap.parse_args()

    out = os.path.abspath(args.outdir)
    shots_dir = os.path.join(out, "_shots")
    shutil.rmtree(shots_dir, ignore_errors=True)

    browser = want_browser(args.browser)
    check_cdn()
    print(f"browser: {browser}")

    page = os.path.join(out, "_render.html")
    shutil.copyfile(os.path.join(HERE, "shots.html"), page)

    port = free_port()
    server = subprocess.Popen([sys.executable, os.path.join(HERE, "shot_server.py"),
                               "--root", out, "--port", str(port)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.5)

    profile = tempfile.mkdtemp(prefix="3dshot_")
    url = f"http://127.0.0.1:{port}/_render.html?model={args.model}"
    proc = subprocess.Popen([browser, "--headless=new", "--disable-gpu-sandbox",
                             "--enable-unsafe-swiftshader", "--no-first-run",
                             "--no-default-browser-check", "--user-data-dir=" + profile,
                             "--window-size=900,900", url],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    print("rendering (headless)…")
    deadline = time.time() + args.timeout
    try:
        while time.time() < deadline:
            if os.path.isdir(shots_dir) and len(os.listdir(shots_dir)) >= 12:
                break
            time.sleep(2)
        have = len(os.listdir(shots_dir)) if os.path.isdir(shots_dir) else 0
        print(f"renders received: {have}/12")
        if have < 12:
            print("WARNING: not all views rendered; composing what exists")
            print("  check the console of shots.html, the WebGL flags, and that three.js loaded:")
            print("  references/troubleshooting.md, 'Previews are empty / black'")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        server.terminate()
        shutil.rmtree(profile, ignore_errors=True)

    def load(tag, i):
        return Image.open(os.path.join(shots_dir, f"{tag}_{i}.png")).convert("RGBA")

    try:
        tex = [load("tex", i) for i in range(6)]
        white = [load("white", i) for i in range(6)]
    except FileNotFoundError as e:
        sys.exit(f"missing render: {e}")

    jobs = [
        (f"{args.prefix}_color.png", lambda: on_white(tex[0], (1200, 1600))),
        (f"{args.prefix}_color_6.png", lambda: collage(tex)),
        (f"{args.prefix}_white.png", lambda: on_white(white[0], (1200, 1600))),
        (f"{args.prefix}_white_6.png", lambda: collage(white)),
    ]
    for name, fn in jobs:
        im = fn()
        p = os.path.join(out, name)
        im.save(p, optimize=True)
        print(f"written {name}  {im.size[0]}x{im.size[1]}  {os.path.getsize(p) // 1024} KB")

    if not args.keep:
        shutil.rmtree(shots_dir, ignore_errors=True)
        os.remove(page)


if __name__ == "__main__":
    main()
