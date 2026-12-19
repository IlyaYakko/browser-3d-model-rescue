"""Print facts about a GLB: generator, extensions, counts, textures, bounding box, LOD check.

Usage:
    python glb_info.py model.glb
    python glb_info.py model.glb --json

The triangle count is the cheapest way to tell an export-quality mesh from the preview LOD
a viewer streams. Sites like Tripo serve a decimated mesh to the browser, and that is what
ends up in the HTTP cache: detail survives through normal maps, the silhouette does not.
"""
import json
import os
import struct
import sys


def image_size(raw):
    """(w, h, fmt) for PNG/JPEG bytes, without requiring Pillow."""
    if raw[:8] == b"\x89PNG\r\n\x1a\n" and len(raw) > 24:
        w, h = struct.unpack_from(">II", raw, 16)
        return w, h, "png"
    if raw[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(raw):
            if raw[i] != 0xFF:
                i += 1
                continue
            marker = raw[i + 1]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD,
                          0xCE, 0xCF):
                h, w = struct.unpack_from(">HH", raw, i + 5)
                return w, h, "jpg"
            seg = struct.unpack_from(">H", raw, i + 2)[0]
            i += 2 + seg
    return None, None, "bin"


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    path = sys.argv[1]
    as_json = "--json" in sys.argv
    data = open(path, "rb").read()
    magic, version, total = struct.unpack_from("<4sII", data, 0)
    offset, chunks = 12, {}
    while offset + 8 <= len(data):
        length, ctype = struct.unpack_from("<I4s", data, offset)
        chunks[ctype] = (offset + 8, length)
        offset += 8 + length + ((4 - length % 4) % 4)
    g = json.loads(data[chunks[b"JSON"][0]:chunks[b"JSON"][0] + chunks[b"JSON"][1]].decode("utf-8"))

    tris = verts = 0
    lo = [1e30] * 3
    hi = [-1e30] * 3
    for mesh in g.get("meshes", []):
        for prim in mesh.get("primitives", []):
            pos = prim.get("attributes", {}).get("POSITION")
            if pos is None:
                continue
            acc = g["accessors"][pos]
            verts += acc["count"]
            tris += (g["accessors"][prim["indices"]]["count"] // 3) if "indices" in prim \
                else acc["count"] // 3
            if "min" in acc and "max" in acc:
                for i in range(3):
                    lo[i] = min(lo[i], acc["min"][i])
                    hi[i] = max(hi[i], acc["max"][i])

    images = []
    bin_off = chunks.get(b"BIN\x00", (None, None))[0]
    for img in g.get("images", []):
        bv = img.get("bufferView")
        if bv is None or bin_off is None:
            images.append({"size": None, "dimensions": None, "mime": img.get("mimeType")})
            continue
        view = g["bufferViews"][bv]
        raw = data[bin_off + view.get("byteOffset", 0):
                   bin_off + view.get("byteOffset", 0) + view["byteLength"]]
        w, h, fmt = image_size(raw)
        images.append({"size": len(raw), "dimensions": [w, h] if w else None,
                       "mime": img.get("mimeType") or fmt})

    info = {
        "file": os.path.abspath(path),
        "size_mb": round(len(data) / 1024 / 1024, 2),
        "gltf_version": version,
        "generator": (g.get("asset") or {}).get("generator"),
        "extensions_required": g.get("extensionsRequired", []),
        "meshes": len(g.get("meshes", [])),
        "materials": [m.get("name") for m in g.get("materials", [])],
        "triangles": tris,
        "vertices": verts,
        "bbox": [[round(v, 3) for v in lo], [round(v, 3) for v in hi]] if lo[0] < 1e29 else None,
        "images": images,
    }

    if as_json:
        print(json.dumps(info, indent=2, ensure_ascii=False))
        return

    print(f"file    : {info['file']}")
    print(f"size    : {info['size_mb']:.2f} MB   glTF v{version}   declared {total}")
    print(f"asset   : {g.get('asset')}")
    if g.get("extensionsUsed"):
        print(f"ext used: {g['extensionsUsed']}")
    if g.get("extensionsRequired"):
        print(f"ext req : {g['extensionsRequired']}  (needs decode_glb.py)")
    print(f"meshes  : {info['meshes']}   materials: {len(g.get('materials', []))}   "
          f"textures: {len(g.get('textures', []))}   images: {len(g.get('images', []))}")
    print(f"triangles: {tris:,}   vertices: {verts:,}")
    if info["bbox"]:
        print(f"bbox    : {info['bbox'][0]} .. {info['bbox'][1]}")
        print(f"size    : {[round(hi[i] - lo[i], 3) for i in range(3)]} (glTF units)")
    for i, im in enumerate(images):
        dims = f"{im['dimensions'][0]}x{im['dimensions'][1]}" if im["dimensions"] else "?"
        print(f"image[{i}]: {dims}   {(im['size'] or 0) / 1024:.0f} KB   {im['mime']}")
    for i, m in enumerate(g.get("materials", [])):
        print(f"material[{i}]: {m.get('name')!r}")

    if tris < 20_000:
        print(f"\nWARNING: {tris:,} triangles is low for print. It can be a viewer LOD or the "
              "project's own face limit (Tripo lets you pick 3.5k), and the export may not be "
              "richer. Detail survives in normal maps on screen, not in the STL silhouette; "
              "check the page's generation settings before promising either.")


if __name__ == "__main__":
    main()
