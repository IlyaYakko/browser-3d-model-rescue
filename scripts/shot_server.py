"""Tiny static server that also accepts PNG uploads from shots.html.

Usage:
    python shot_server.py --root ./out --port 8766
"""
import argparse
import http.server
import os
import urllib.parse


class Handler(http.server.SimpleHTTPRequestHandler):
    root = "."
    shots = "_shots"

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=type(self).root, **kw)

    def do_POST(self):
        q = urllib.parse.urlparse(self.path)
        name = urllib.parse.parse_qs(q.query).get("name", ["shot"])[0]
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        os.makedirs(type(self).shots, exist_ok=True)
        with open(os.path.join(type(self).shots, name + ".png"), "wb") as fh:
            fh.write(body)
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *a):
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".")
    ap.add_argument("--port", type=int, default=8766)
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()
    Handler.root = os.path.abspath(args.root)
    Handler.shots = os.path.join(Handler.root, "_shots")
    print(f"serving {Handler.root} on http://{args.host}:{args.port}")
    http.server.ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
