"""Turn a page dump (from assets/collect_page_sources.js) into prompt.txt + art files.

Usage:
    python parse_sources.py page_sources.json --out ./out/sources
    python parse_sources.py page_sources.json --out ./out/sources --prompt "exact prompt text"
"""
import argparse
import json
import os
import re
import urllib.request

UA = {"User-Agent": "Mozilla/5.0"}
PROMPT_LABELS = re.compile(r"^\s*(Промпт|Prompt|Описание|Description)\s*:?\s*$", re.I)
SENTENCE = re.compile(r"[A-Za-z][A-Za-z0-9,'\-\s]{40,300}")


def guess_prompt(data):
    text = data.get("text", "") or ""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if PROMPT_LABELS.match(line):
            for nxt in lines[i + 1:i + 4]:
                if len(nxt.strip()) > 20:
                    return nxt.strip()
    # fall back: longest latin sentence that is not UI chrome
    best = ""
    for m in SENTENCE.finditer(data.get("textContent", "") or text):
        s = m.group(0).strip()
        if len(s) > len(best) and not re.search(r"https?://|©|\.js|\.png", s):
            best = s
    return best


def pick_images(images):
    ref, preview, other = [], [], []
    for im in images:
        src = im.get("src", "")
        low = src.lower()
        if re.search(r"input|reference|_ref|/ref", low):
            ref.append(im)
        elif re.search(r"studio_mesh|preview|render|thumb", low):
            preview.append(im)
        elif im.get("w", 0) >= 300 and im.get("h", 0) >= 300:
            other.append(im)
    return ref, preview, other


def download(url, path):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    with open(path, "wb") as fh:
        fh.write(data)
    return len(data)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dump")
    ap.add_argument("--out", default="sources")
    ap.add_argument("--prompt", default=None, help="override the detected prompt")
    args = ap.parse_args()

    data = json.load(open(args.dump, encoding="utf-8"))
    os.makedirs(args.out, exist_ok=True)

    prompt = args.prompt or guess_prompt(data)
    ref, preview, other = pick_images(data.get("images", []))

    lines = ["SOURCE DATA", "=" * 60, ""]
    lines.append(f"page      : {data.get('url', '?')}")
    lines.append(f"collected : {data.get('savedAt', '?')}")
    lines.append("")
    lines.append("PROMPT")
    lines.append("-" * 60)
    lines.append(prompt or "(not found — ask the user to copy it from the panel)")
    open(os.path.join(args.out, "prompt.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print(f"prompt: {prompt[:120] if prompt else '(not found)'}")

    saved = []
    for bucket, name in ((ref, "reference"), (preview, "preview"), (other[:2], "image")):
        for n, im in enumerate(bucket[:2], 1):
            ext = os.path.splitext(im["src"].split("?")[0])[1] or ".jpg"
            dst = os.path.join(args.out, f"{name}_{n}{ext}")
            try:
                size = download(im["src"], dst)
                saved.append((dst, size))
                print(f"saved {dst} ({size // 1024} KB)")
            except Exception as e:
                print(f"skip {name}_{n}: {type(e).__name__} {e}")

    with open(os.path.join(args.out, "page_dump.json"), "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    print(f"done: {len(saved)} image(s) -> {args.out}")


if __name__ == "__main__":
    main()
