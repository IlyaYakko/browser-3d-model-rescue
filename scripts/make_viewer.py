"""Build a self-contained viewer: viewer.html + model_data.js (model baked in base64).

Double-clicking viewer.html then works with no server: browsers refuse to fetch a .glb
from file://, but they happily load a same-folder .js.

Usage:
    python make_viewer.py model.glb ./out --title "Knight" --bake
    python make_viewer.py model.glb ./out --no-bake     # needs a local http server
"""
import argparse
import base64
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "..", "assets", "viewer_template.html")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", help="GLB that the viewer should show")
    ap.add_argument("outdir")
    ap.add_argument("--title", default="3D model")
    ap.add_argument("--model-name", default="model_color.glb",
                    help="file name shown in the page and fetched over http")
    ap.add_argument("--bake", dest="bake", action="store_true", default=True,
                    help="embed the model into model_data.js so file:// works")
    ap.add_argument("--no-bake", dest="bake", action="store_false")
    ap.add_argument("--bake-from", default=None,
                    help="optional smaller GLB to embed (e.g. the original meshopt file) "
                         "while still copying --src as the visible model")
    args = ap.parse_args()

    os.makedirs(args.outdir, exist_ok=True)
    html = open(TEMPLATE, encoding="utf-8").read()
    html = html.replace("__TITLE__", args.title).replace("__MODEL__", args.model_name)
    out_html = os.path.join(args.outdir, "viewer.html")
    with open(out_html, "w", encoding="utf-8") as fh:
        fh.write(html)
    print(f"written {out_html}")

    if args.bake:
        bake_src = args.bake_from or args.src
        data = open(bake_src, "rb").read()
        b64 = base64.b64encode(data).decode("ascii")
        out_js = os.path.join(args.outdir, "model_data.js")
        with open(out_js, "w", encoding="ascii") as fh:
            fh.write('window.MODEL_B64="' + b64 + '";\n')
        print(f"written {out_js} ({os.path.getsize(out_js) / 1024 / 1024:.1f} MB, "
              f"from {len(data) / 1024 / 1024:.1f} MB {os.path.basename(bake_src)})")

    dst = os.path.join(args.outdir, args.model_name)
    if os.path.abspath(args.src) != os.path.abspath(dst):
        shutil.copyfile(args.src, dst)
        print(f"copied {dst}")


if __name__ == "__main__":
    main()
