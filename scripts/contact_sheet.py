"""Render every GLB in a folder into one contact-sheet image, so the user can point at theirs.

Why this exists: a cache scan can find ten models from the same service and there is often
no way to tell which is which. Yandex Browser stores no URLs in its cache index at all, so
size and file name mean nothing, and asking "which one is yours?" without a picture is
useless. Rendering every candidate with three.js — meshopt included — answers the question
in one glance.

Usage:
    python contact_sheet.py --dir ./work/extracted --out ./work/contact_sheet.png
    python contact_sheet.py --dir ./work/extracted --cols 4 --max 16 --keep

The page is served over a local http server because browsers refuse to fetch .glb from
file://; nothing is opened on the user's screen.
"""
import argparse
import glob
import http.server
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
from functools import partial

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "..", "assets", "contact_sheet.html")
THREE_CDN = "https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def cdn_ok():
    try:
        import urllib.request
        with urllib.request.urlopen(THREE_CDN, timeout=10) as r:
            return r.status == 200
    except Exception:
        return False


def human(n):
    return f"{n / 1024 / 1024:.1f} MB" if n > 1024 * 1024 else f"{n / 1024:.0f} KB"


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def serve(directory, port):
    handler = partial(QuietHandler, directory=directory)
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", required=True, help="folder with candidate .glb files")
    ap.add_argument("--out", default=None, help="PNG path (default: <dir>/contact_sheet.png)")
    ap.add_argument("--cols", type=int, default=3)
    ap.add_argument("--cell", type=int, default=480, help="cell size in px")
    ap.add_argument("--gap", type=int, default=8)
    ap.add_argument("--max", type=int, default=12)
    ap.add_argument("--glob", default="*.glb")
    ap.add_argument("--browser", default="auto")
    ap.add_argument("--timeout", type=int, default=240)
    ap.add_argument("--keep", action="store_true", help="keep the generated _contact.html")
    ap.add_argument("--skip-cdn-check", action="store_true")
    args = ap.parse_args()

    folder = os.path.abspath(args.dir)
    files = [p for p in glob.glob(os.path.join(folder, args.glob)) if os.path.isfile(p)]
    files.sort(key=os.path.getsize, reverse=True)
    files = files[:args.max]
    if not files:
        sys.exit(f"no {args.glob} files in {folder}")
    names = [os.path.basename(p) for p in files]

    if not shutil.which("node"):
        sys.exit("Node.js is required for the contact sheet (it drives the headless browser).")
    if not args.skip_cdn_check and not cdn_ok():
        sys.exit("cannot reach the three.js CDN — the contact sheet renders in a headless "
                 "browser that loads three.js from jsdelivr. Check the network/proxy.")

    out = os.path.abspath(args.out or os.path.join(folder, "contact_sheet.png"))
    rows = (len(names) + args.cols - 1) // args.cols
    width = args.cols * args.cell + (args.cols - 1) * args.gap
    height = rows * args.cell + (rows - 1) * args.gap

    html = open(TEMPLATE, encoding="utf-8").read()
    html = html.replace("__TITLE__", "contact sheet")
    html = html.replace("__MODELS__", json.dumps(names))
    html = html.replace("__COLS__", str(args.cols))
    html = html.replace("__CELL__", str(args.cell))
    html = html.replace("__GAP__", str(args.gap))
    html = html.replace("__LABELW__", str(args.cell - 24))
    page_name = "_contact.html"
    page = os.path.join(folder, page_name)
    with open(page, "w", encoding="utf-8") as fh:
        fh.write(html)

    port = free_port()
    httpd = serve(folder, port)
    print(f"rendering {len(names)} model(s) headless — no windows will open")
    try:
        cmd = ["node", os.path.join(HERE, "page_shot.js"),
               f"http://127.0.0.1:{port}/{page_name}",
               "--screenshot", out,
               "--width", str(width + 20), "--height", str(height + 80),
               "--timeout", str(args.timeout), "--browser", args.browser]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.stdout.strip():
            print(proc.stdout.strip())
        if proc.returncode != 0:
            if proc.stderr.strip():
                print(proc.stderr.strip(), file=sys.stderr)
            sys.exit("contact sheet failed — see the status line above "
                     "(references/troubleshooting.md, 'Previews are empty')")
    finally:
        httpd.shutdown()
        if not args.keep:
            try:
                os.remove(page)
            except OSError:
                pass

    print(f"\nwritten {out}  ({width}x{height})")
    print("Ask the user which one is theirs — quote the numbers:")
    for n, name in enumerate(names, 1):
        print(f"  #{n:<3}{human(os.path.getsize(os.path.join(folder, name))):>9}  {name}")


if __name__ == "__main__":
    main()
