"""Recover 3D assets from a Chromium cache directory (Windows / macOS / Linux).

Files in a Chromium cache are named by hash (f_009a5c, data_3 ...). This script ignores
names and looks at the bytes: glTF, FBX, OBJ, PLY, STL and ZIP are detected by magic,
so it works the same for every site.

Usage:
    python extract_assets.py --cache "<profile>/Cache/Cache_Data" --out ./extracted
    python extract_assets.py --cache ... --out ... --min-size 32 --all
"""
import argparse
import hashlib
import json
import os
import re
import struct
import sys

SIMPLE_MAGIC = 0xFCFB6D1BA7725C30
MAGICS = [
    (b"glTF", "glb"),
    (b"Kaydara FBX Binary  \x00", "fbx"),
    (b"ply\n", "ply"),
    (b"ply\r\n", "ply"),
    (b"PK\x03\x04", "zip"),
    (b"USDZ", "usdz"),
]
OBJ_RE = re.compile(rb"\nv\s+[-0-9.]+\s+[-0-9.]+\s+[-0-9.]+.*\nf\s+", re.S)
STL_ASCII_RE = re.compile(rb"solid\s+\S+.*facet\s+normal", re.S)


def cache_key(data):
    """Best-effort URL of a Chromium simple-cache entry (header is not always present)."""
    try:
        magic, _ver, klen, _hash = struct.unpack_from("<QIIQ", data, 0)
        if magic != SIMPLE_MAGIC or not (0 < klen <= 2048) or 24 + klen > len(data):
            return None
        key = data[24:24 + klen].decode("utf-8", "replace")
        if not re.match(r"^(https?|blob|data)[:/]", key):
            return None
        return key
    except Exception:
        return None


def url_hints(cache_dir, limit=40):
    """URLs stored in the cache index — helps identify which site an asset came from."""
    import collections
    scores = collections.Counter()
    for name in ("index", "data_0", "data_1", "data_2", "data_3"):
        p = os.path.join(cache_dir, name)
        if not os.path.isfile(p):
            continue
        try:
            blob = open(p, "rb").read()
        except OSError:
            continue
        for m in re.finditer(rb"https?://[\x21-\x7e]{12,300}", blob):
            url = m.group(0).decode("utf-8", "ignore")
            low = url.lower()
            if re.search(r"\.(glb|gltf|fbx|obj|stl|ply|usdz|zip)(\?|$)", low):
                scores[url.split("?")[0]] += 5
            elif re.search(r"(model|mesh|asset|task|generate|3d|studio|cdn)", low):
                scores[url.split("?")[0]] += 2
    return [u for u, _ in scores.most_common(limit)]


def trim(data):
    """Strip trailing padding that cache entries carry after the payload."""
    return data.rstrip(b"\x00")


def detect(data):
    """Return list of (format, offset, payload_bytes)."""
    out = []
    seen_offsets = set()

    i = data.find(b"glTF")
    while i != -1:
        if i + 20 <= len(data):
            version, total = struct.unpack_from("<II", data, i + 4)
            chunk_len, chunk_type = struct.unpack_from("<I4s", data, i + 12)
            if version == 2 and chunk_type in (b"JSON", b"BIN\x00") and 32 <= total <= len(data) - i:
                out.append(("glb", i, data[i:i + total]))
                seen_offsets.add(i)
        i = data.find(b"glTF", i + 1)

    for magic, fmt in MAGICS:
        start = 0
        while True:
            i = data.find(magic, start)
            if i == -1:
                break
            start = i + 1
            if i in seen_offsets:
                continue
            if fmt == "zip" and i > 0 and data[i - 1:i] == b"":
                pass
            payload = trim(data[i:])
            if fmt == "ply":
                if not (payload.lower().startswith(b"ply") and b"element" in payload[:2000]):
                    continue
            if fmt == "fbx" and len(payload) < 4096:
                continue
            out.append((fmt, i, payload))
            seen_offsets.add(i)

    if not out:
        m = STL_ASCII_RE.search(data)
        if m and b"endfacet" in data:
            out.append(("stl", m.start(), trim(data[m.start():])))
        m = OBJ_RE.search(data[:8 * 1024 * 1024])
        if m and b"\nf " in data:
            out.append(("obj", m.start(), trim(data[m.start():])))

    return out


def glb_textures(payload):
    """Return [(extension, bytes)] for images embedded in a GLB."""
    try:
        offset, json_chunk, bin_off = 12, None, None
        while offset + 8 <= len(payload):
            length, ctype = struct.unpack_from("<I4s", payload, offset)
            if ctype == b"JSON":
                json_chunk = payload[offset + 8: offset + 8 + length]
            elif ctype == b"BIN\x00":
                bin_off = offset + 8
            offset += 8 + length + ((4 - length % 4) % 4)
        if not json_chunk or bin_off is None:
            return []
        g = json.loads(json_chunk.decode("utf-8"))
        out = []
        for n, img in enumerate(g.get("images", [])):
            bv_index = img.get("bufferView")
            if bv_index is None:
                continue
            bv = g["bufferViews"][bv_index]
            start = bin_off + bv.get("byteOffset", 0)
            raw = payload[start: start + bv["byteLength"]]
            mime = img.get("mimeType", "")
            ext = ".png" if "png" in mime else ".jpg" if "jpeg" in mime else ".bin"
            out.append((ext, raw))
        return out
    except Exception:
        return []


def human(n):
    return f"{n / 1024 / 1024:.1f} MB" if n > 1024 * 1024 else f"{n / 1024:.0f} KB"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cache", required=True, help="cache directory (…/Cache/Cache_Data)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--min-size", type=int, default=64, help="minimum payload size, KB (default 64)")
    ap.add_argument("--all", action="store_true", help="keep every candidate, not just the best per format")
    ap.add_argument("--extract-textures", action="store_true", help="also dump textures embedded in GLBs")
    ap.add_argument("--list-only", action="store_true")
    args = ap.parse_args()

    if not os.path.isdir(args.cache):
        sys.exit(f"cache directory not found: {args.cache}")

    os.makedirs(args.out, exist_ok=True)
    min_bytes = args.min_size * 1024

    files = []
    for root, _dirs, names in os.walk(args.cache):
        for n in names:
            p = os.path.join(root, n)
            try:
                if os.path.getsize(p) >= 1024:
                    files.append((os.path.getsize(p), p))
            except OSError:
                pass
    files.sort(reverse=True)

    seen = {}
    report = []
    locked = 0
    with_key = 0

    for size, path in files:
        try:
            with open(path, "rb") as fh:
                data = fh.read()
        except OSError:
            locked += 1
            continue

        hits = detect(data)
        if not hits:
            continue

        url = cache_key(data)
        if url:
            with_key += 1
        for fmt, offset, payload in hits:
            if len(payload) < min_bytes:
                continue
            digest = hashlib.sha1(payload).hexdigest()
            if digest in seen:
                continue
            seen[digest] = True
            report.append({
                "format": fmt,
                "size": len(payload),
                "sha1": digest,
                "cache_file": os.path.basename(path),
                "offset": offset,
                "url": url,
            })

    # ranking: glTF first (best for our pipeline), then by size
    rank = {"glb": 0, "fbx": 1, "obj": 2, "ply": 3, "zip": 4, "usdz": 5, "stl": 6}
    report.sort(key=lambda r: (rank.get(r["format"], 9), -r["size"]))

    if not args.all:
        best = {}
        kept = []
        for r in report:
            if best.get(r["format"], 0) < 10:      # keep up to 10 of each format
                best[r["format"]] = best.get(r["format"], 0) + 1
                kept.append(r)
        report = kept

    for n, r in enumerate(report, 1):
        r["file"] = f"asset_{n:02d}_{int(r['size'] / 1024 / 1024)}MB_{r['sha1'][:8]}.{r['format']}"
        if not args.list_only:
            payload = None
            for _s, path in files:
                if os.path.basename(path) == r["cache_file"]:
                    with open(path, "rb") as fh:
                        payload = fh.read()[r["offset"]:r["offset"] + r["size"]]
                    break
            if payload:
                with open(os.path.join(args.out, r["file"]), "wb") as fh:
                    fh.write(payload)
                if args.extract_textures and r["format"] == "glb":
                    # One folder per asset: writing every GLB into out/textures/ silently
                    # leaves the last model's maps next to the model the user picked.
                    tex_dir = os.path.join(args.out, "textures",
                                           os.path.splitext(r["file"])[0])
                    os.makedirs(tex_dir, exist_ok=True)
                    tex = glb_textures(payload)
                    r["textures"] = len(tex)
                    for n, (ext, raw) in enumerate(tex, 1):
                        with open(os.path.join(tex_dir, f"image_{n}{ext}"), "wb") as fh:
                            fh.write(raw)

    with open(os.path.join(args.out, "report.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)

    print(f"scanned {len(files)} cache files, {locked} locked/skipped")
    if locked:
        print(f"note: {locked} file(s) could not be read — the browser may still be running. "
              "Payloads in f_* entries are usually readable anyway; re-run after closing "
              "the browser only if something seems missing.")
    if report and not with_key:
        print("note: this cache stores no URLs (Yandex and some Chromium builds drop the "
              "index keys), so file names cannot tell you which model is which. "
              "Use scripts/contact_sheet.py to look at them.")

    if not report:
        print("No 3D assets found.")
        print("Hints: is the browser really closed? was the model open in the viewer? "
              "try --min-size 16, or see references/troubleshooting.md")
        return

    print(f"\n{'#':<3}{'FORMAT':<8}{'SIZE':>10}  {'FROM':<14} FILE")
    for n, r in enumerate(report, 1):
        print(f"{n:<3}{r['format']:<8}{human(r['size']):>10}  {r['cache_file']:<14} {r['file']}")
    print(f"\nreport: {os.path.join(args.out, 'report.json')}")

    hints = url_hints(args.cache)
    if hints:
        print("\nURLs seen in this cache (helps pick the right site/asset):")
        for u in hints[:12]:
            print("  " + u[:140])

    glbs = [r for r in report if r["format"] == "glb"]
    if len(glbs) > 1:
        print(f"\n{len(glbs)} GLB candidates — do not guess from the size. Render a contact "
              "sheet and ask the user which one is theirs:")
        print(f"  python scripts/contact_sheet.py --dir {args.out} --out {args.out}/contact_sheet.png")
    print("Next: python scripts/decode_glb.py <glb> --out <file>")


if __name__ == "__main__":
    main()
