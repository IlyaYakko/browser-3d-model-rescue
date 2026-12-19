"""Make a glTF file readable for normal tools (meshopt + quantization aware).

Many services export with EXT_meshopt_compression and KHR_mesh_quantization. Both are
legal glTF, but Python loaders (trimesh, pygltflib) cannot decode them, so a naive import
fails or produces garbage. glTF-Transform does it correctly.

Usage:
    python decode_glb.py model.glb --out model_clean.glb
"""
import argparse
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile


def gltf_json(path):
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:4] != b"glTF":
        raise SystemExit(f"not a GLB file: {path}")
    offset = 12
    while offset + 8 <= len(data):
        length, ctype = struct.unpack_from("<I4s", data, offset)
        if ctype == b"JSON":
            return json.loads(data[offset + 8: offset + 8 + length].decode("utf-8"))
        offset += 8 + length + ((4 - length % 4) % 4)
    raise SystemExit("no JSON chunk in GLB")


def run(cmd):
    print("$", " ".join(cmd))
    proc = subprocess.run(cmd, shell=(os.name == "nt"), capture_output=True, text=True)
    if proc.returncode != 0:
        sys.exit(f"command failed:\n{proc.stdout}\n{proc.stderr}")
    return proc.stdout


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src")
    ap.add_argument("--out", required=True)
    ap.add_argument("--keep-temp", action="store_true")
    args = ap.parse_args()

    info = gltf_json(args.src)
    out_dir = os.path.dirname(os.path.abspath(args.out))
    os.makedirs(out_dir, exist_ok=True)
    used = set(info.get("extensionsUsed", [])) | set(info.get("extensionsRequired", []))
    meshopt = "EXT_meshopt_compression" in used
    quantized = "KHR_mesh_quantization" in used
    print(f"extensions: {sorted(used) or 'none'}")
    print(f"meshopt: {meshopt}   quantized: {quantized}")

    if not meshopt and not quantized:
        shutil.copyfile(args.src, args.out)
        print(f"plain glTF — copied to {args.out}")
        return

    if not shutil.which("npx") and not shutil.which("npx.cmd"):
        sys.exit("Node.js (npx) is required to decode meshopt/quantized glTF. Install Node 18+.")

    tmpdir = tempfile.mkdtemp(prefix="gltfdecode_")
    step1 = os.path.join(tmpdir, "step1.glb")
    cli = ["npx", "--yes", "@gltf-transform/cli"]

    if meshopt:
        run(cli + ["copy", args.src, step1])
        current = step1
    else:
        current = args.src

    if quantized:
        run(cli + ["dequantize", current, args.out])
    else:
        shutil.copyfile(current, args.out)

    if not args.keep_temp:
        shutil.rmtree(tmpdir, ignore_errors=True)

    out_info = gltf_json(args.out)
    still = set(out_info.get("extensionsRequired", []))
    print(f"done: {args.out}  ({os.path.getsize(args.out) / 1024 / 1024:.1f} MB)")
    if still:
        print(f"WARNING: still requires {sorted(still)} — verify before converting")


if __name__ == "__main__":
    main()
