"""Look for the generation prompt inside the HTTP cache (cheap, no browser needed).

Reality check: on most services the prompt arrives through an authenticated API call and
is not in the mesh cache at all. This script is a cheap "did we get lucky?" pass — it must
not be trusted to produce a clean list, and it must not write junk into the deliverable
folder. So: prompt-shaped keys only, one candidate per value, a hard cap, and an optional
task id to pin the search to the model the user actually opened.

Usage:
    python scan_for_sources.py --cache "<cache dir>" --task 25f58cf8-...
    python scan_for_sources.py --cache "<cache dir>" --out ./work/sources
"""
import argparse
import json
import os
import re

# Keys that actually hold a generation prompt. `name` and `description` are deliberately
# absent: they match torrent titles, film metadata and gallery captions, which drown the
# one useful hit (a real run returned 130 "candidates" of TV episodes and zero prompts).
PROMPT_KEYS = ("prompt", "text_prompt", "negative_prompt", "prompt_text")
EXTRA_KEYS = ("description", "caption", "slogan", "name")

JUNK = re.compile(
    r"(1080p|2160p|720p|web-?dl|webrip|bluray|hdtv|x264|x265|hevc|aac|dts|"
    r"s\d{2}e\d{2}|season\s*\d|\.(mkv|mp4|avi|torrent|zip|rar)\b)", re.I)


def looks_like_prompt(value):
    if len(value.split()) < 3:
        return False
    if JUNK.search(value):
        return False
    if value.lower().startswith(("http", "www.", "/", "c:\\")):
        return False
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--out", default=os.path.join("work", "sources"),
                    help="where to write hits (default: ./work/sources, never the deliverable)")
    ap.add_argument("--task", default="", help="task/model id: keeps only entries containing it")
    ap.add_argument("--include-names", action="store_true",
                    help="also match name/description keys (noisy; use with --task)")
    ap.add_argument("--min-len", type=int, default=24)
    ap.add_argument("--max", type=int, default=20)
    args = ap.parse_args()

    keys = PROMPT_KEYS + (EXTRA_KEYS if args.include_names else ())
    pattern = re.compile(r'"(?:%s)"\s*:\s*"((?:[^"\\]|\\.){20,600})"' % "|".join(keys))
    needle = args.task.encode() if args.task else None
    hits, scanned = [], 0

    for name in os.listdir(args.cache):
        p = os.path.join(args.cache, name)
        if not os.path.isfile(p):
            continue
        try:
            data = open(p, "rb").read()
        except OSError:
            continue
        if needle and needle not in data:
            continue
        scanned += 1
        if b'"' not in data:
            continue
        text = data.decode("utf-8", "ignore")
        for m in pattern.finditer(text):
            value = m.group(1).encode().decode("unicode_escape", "ignore").strip()
            value = re.sub(r"\s+", " ", value)
            if len(value) < args.min_len or not looks_like_prompt(value):
                continue
            hits.append({"field": m.group(0).split('"')[1], "value": value, "cache_file": name})

    seen, unique = set(), []
    for h in hits:
        if h["value"] not in seen:
            seen.add(h["value"])
            unique.append(h)
    unique = unique[:args.max]

    print(f"scanned {scanned} cache entr{'y' if scanned == 1 else 'ies'}"
          + (f" containing {args.task}" if args.task else "")
          + f", found {len(unique)} prompt-shaped value(s)")
    if not unique:
        print("No prompt-like JSON in the cache — expected on most services.")
        print("Fall back to assets/collect_page_sources.js (needs the page open).")
        return

    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, "cache_sources.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(unique, fh, ensure_ascii=False, indent=2)
    print(f"-> {path}")
    for h in unique[:10]:
        print(f"  [{h['field']}] {h['value'][:120]}")
    if len(unique) >= args.max:
        print(f"  (capped at {args.max}; raise --max if the real prompt may be further down)")
    print("Verify the hit against the model id before putting it in README.txt.")


if __name__ == "__main__":
    main()
