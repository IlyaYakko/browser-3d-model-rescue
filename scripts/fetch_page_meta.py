"""Recover the prompt, tags and reference art from the model's public page.

Many studios publish a shareable project page, and that page carries schema.org JSON-LD with
the original prompt, keywords, author and a display render. No browser session, no console,
no cache database needed — just the URL the user already has.

This is the first thing to try for sources, before the console fallback: it costs one HTTP
request and usually answers the question completely.

Usage:
    python fetch_page_meta.py "https://studio.tripo3d.ai/3d-model/..." --out ./out/sources
"""
import argparse
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from html import unescape

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")


def fetch(url, timeout=30):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "en-US,en;q=0.9",
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(), r.headers.get("Content-Type", "")


def ld_blocks(html):
    pat = r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>'
    for m in re.finditer(pat, html, re.S | re.I):
        try:
            yield json.loads(unescape(m.group(1)).strip())
        except json.JSONDecodeError:
            continue


def walk(node):
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from walk(value)
    elif isinstance(node, list):
        for item in node:
            yield from walk(item)


def first(node, *keys):
    for k in keys:
        v = node.get(k)
        if isinstance(v, (str, list)) and v:
            return v
    return None


def meta_tag(html, *names):
    for name in names:
        pat = (r'<meta[^>]+(?:property|name)=["\']%s["\'][^>]*content=["\'](.*?)["\']'
               % re.escape(name))
        m = re.search(pat, html, re.I | re.S)
        if m:
            return unescape(m.group(1)).strip()
        pat_rev = (r'<meta[^>]+content=["\'](.*?)["\'][^>]+(?:property|name)=["\']%s["\']'
                   % re.escape(name))
        m = re.search(pat_rev, html, re.I | re.S)
        if m:
            return unescape(m.group(1)).strip()
    return None


def extras(html):
    """Best-effort scrape of SSR payload: reference URLs and (maybe) generation settings.

    Studio pages (Tripo among them) embed a Nuxt payload next to the JSON-LD. It is not a
    documented API: `face_limit` can appear once per project on a page that also lists
    related projects, and sometimes only as a positional value. So report a face limit only
    when it is unambiguous; otherwise list the candidates and say so.
    """
    out = {}
    limits = sorted({int(v) for v in re.findall(r'"face_limit"\s*:\s*(\d+)', html)})
    if len(limits) == 1:
        out["face_limit"] = limits[0]
    elif limits:
        out["face_limit_candidates"] = limits
    for mode in ("image_to_model", "text_to_model", "multiview_to_model", "image_edit_to_model"):
        if f'"{mode}"' in html:
            out["mode"] = mode
            break
    urls = sorted(set(re.findall(r'https://[^"\\\s<>]+\.(?:png|webp|jpg|jpeg)', html)))
    refs = [u for u in urls if "/input" in u or "reference" in u.lower()]
    display = [u for u in urls if "display" in u]
    if refs:
        out["reference_candidates"] = refs[:5]
    if display:
        out["display_candidates"] = display[:3]
    return out


def sniff_ext(raw, url):
    """Sites often serve a PNG under a .webp name — name the file by its bytes."""
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if raw[:2] == b"\xff\xd8":
        return ".jpg"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return ".webp"
    return os.path.splitext(urllib.parse.urlparse(url).path)[1] or ".bin"


def extract(html):
    out = {}
    works, people = [], []
    for block in ld_blocks(html):
        for node in walk(block):
            types = node.get("@type")
            types = types if isinstance(types, list) else [types]
            if any(t in ("CreativeWork", "Product", "3DModel", "VisualArtwork")
                   for t in types if isinstance(t, str)):
                works.append(node)
            if any(t == "Person" for t in types if isinstance(t, str)) and node.get("name"):
                people.append(node["name"])

    # Prefer the node that actually has a description or keywords.
    works.sort(key=lambda n: (bool(n.get("keywords")), bool(n.get("description"))), reverse=True)
    work = works[0] if works else {}
    image = work.get("image")
    if isinstance(image, list):
        image = image[0] if image else None
    if isinstance(image, dict):
        image = image.get("contentUrl") or image.get("url")

    out["title"] = work.get("name") or meta_tag(html, "og:title") or None
    out["prompt"] = work.get("description") or meta_tag(html, "og:description")
    keywords = work.get("keywords")
    if isinstance(keywords, str):
        keywords = [k.strip() for k in keywords.split(",") if k.strip()]
    out["tags"] = keywords or None
    creator = work.get("creator") or work.get("author")
    author = creator.get("name") if isinstance(creator, dict) else creator
    out["author"] = author or (people[0] if people else None)
    out["date"] = work.get("datePublished")
    out["reference_image"] = image or meta_tag(html, "og:image")
    out["page_description"] = meta_tag(html, "description")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("url", nargs="?", help="project page URL")
    ap.add_argument("--html-file", default=None,
                    help="parse a saved HTML dump instead of fetching (offline / console dump)")
    ap.add_argument("--out", default=os.path.join("work", "sources"))
    ap.add_argument("--timeout", type=int, default=30)
    args = ap.parse_args()

    if args.html_file:
        html = open(args.html_file, "rb").read().decode("utf-8", "replace")
        url = args.url or args.html_file
    else:
        if not args.url:
            sys.exit("pass a URL or --html-file")
        url = args.url
        try:
            raw, ctype = fetch(url, args.timeout)
        except Exception as e:
            sys.exit(f"cannot fetch the page: {e}\n"
                     "A page that needs a login will not work here — fall back to the console "
                     "snippet in references/sources-and-console.md.")
        if "html" not in ctype.lower():
            sys.exit(f"expected HTML, got {ctype or 'unknown'} — is this the project page URL?")
        html = raw.decode("utf-8", "replace")

    data = extract(html)
    extra = extras(html)
    data["url"] = url
    if not (data.get("prompt") or data.get("title")):
        sys.exit("no schema.org metadata and no meta description found on this page — "
                 "the site probably renders the project client-side. Use the console fallback.")

    os.makedirs(args.out, exist_ok=True)
    data["page_extras"] = extra
    ref_path = None
    if data.get("reference_image"):
        try:
            img, _ = fetch(data["reference_image"], args.timeout)
            ext = sniff_ext(img, data["reference_image"])
            ref_path = os.path.join(args.out, "reference" + ext)
            with open(ref_path, "wb") as fh:
                fh.write(img)
            data["reference_file"] = ref_path
        except Exception as e:
            print(f"warning: could not download the reference image: {e}")

    # The SSR payload usually points at the original input image, which is the art the model
    # was actually generated from — more useful for a "why does it look like this" question
    # than the polished display render. Signed URLs expire, so save a copy now.
    if extra.get("reference_candidates"):
        url = extra["reference_candidates"][0]
        try:
            img, _ = fetch(url, args.timeout)
            ext = os.path.splitext(urllib.parse.urlparse(url).path)[1] or ".png"
            p = os.path.join(args.out, "reference_input" + ext)
            with open(p, "wb") as fh:
                fh.write(img)
            data["reference_input_file"] = p
            print(f"original input image: {p}")
        except Exception as e:
            print(f"warning: could not download the original input image (signed URL may have "
                  f"expired): {e}")

    with open(os.path.join(args.out, "metadata.json"), "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)

    lines = [f"«{data.get('title') or 'model'}» — recovered from the public project page",
             f"URL: {args.url}"]
    if data.get("author"):
        lines.append(f"Author: {data['author']}")
    if data.get("date"):
        lines.append(f"Published: {data['date']}")
    lines.append("")
    lines.append("PROMPT")
    lines.append(data.get("prompt") or "(not published)")
    if data.get("tags"):
        lines.append("")
        lines.append("TAGS")
        lines.append(", ".join(data["tags"]))
    if data.get("page_description"):
        lines += ["", "PAGE DESCRIPTION", data["page_description"]]
    if ref_path:
        lines += ["", f"REFERENCE IMAGE: {ref_path}"]
    prompt_file = os.path.join(args.out, "prompt.txt")
    with open(prompt_file, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")

    print(f"written {prompt_file}")
    print(f"prompt: {(data.get('prompt') or '(not published)')[:120]}")
    if data.get("tags"):
        print(f"tags  : {', '.join(data['tags'])[:120]}")
    if ref_path:
        print(f"image : {ref_path}")
    if extra.get("face_limit"):
        print(f"note  : project face_limit = {extra['face_limit']} — compare it with the mesh "
              "triangle count before calling a low-poly mesh a viewer LOD")
    elif extra.get("face_limit_candidates"):
        print(f"note  : the page lists several face_limit values "
              f"({', '.join(str(v) for v in extra['face_limit_candidates'])}), so the project's "
              "own limit cannot be pinned down from HTML alone — describe the mesh as low-poly "
              "instead of guessing whether it is a LOD")


if __name__ == "__main__":
    main()
