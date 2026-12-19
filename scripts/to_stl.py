"""Convert a mesh (GLB/GLTF/OBJ/PLY/STL/FBX) into a print-ready STL, with honest numbers.

- detects the up axis (glTF/FBX are Y-up, OBJ/STL/PLY are Z-up) and stands the model
  on the bed;
- centres it in XY, scales it to a target height in millimetres;
- writes one full-detail STL;
- reports footprint, surface area and — only when the mesh is closed — solid volume.

Why volume needs a gate: AI-generated models are shell soup (hundreds of overlapping
patches), so the mesh is open. `trimesh.volume` on an open surface is a signed sum that
has no physical meaning: on the test backpack it claimed 1105 cm3 (~1.4 kg of PLA) for a
print that really needs ~200 g. A wrong number is worse than no number, because the user
budgets filament with it. For open meshes report surface area instead, and let the slicer
do the real material math.

No decimation. Simplifiers collapse edges independently per patch, so the seams open up
and the model looks cracked. The full mesh slices fine; keep it.

Usage:
    python to_stl.py model.glb ./out --height 150
    python to_stl.py model.glb ./out --height auto --name knight --up z
    python to_stl.py model.glb ./out --height 150 --json ./out/geometry.json
"""
import argparse
import json
import os
import sys

import numpy as np
import trimesh

UP_BY_EXT = {".glb": "y", ".gltf": "y", ".fbx": "y", ".obj": "z", ".stl": "z", ".ply": "z"}

# Diagnostics that are O(n) but heavy on millions of triangles. Above this count we skip
# them and say so — a 2M-triangle report is not worth minutes of waiting.
DIAG_FACE_LIMIT = 400_000


def load_any(path):
    scene = trimesh.load(path, force="scene")
    if hasattr(scene, "to_geometry"):
        return scene.to_geometry()
    if isinstance(scene, trimesh.Trimesh):
        return scene
    return trimesh.util.concatenate(list(scene.geometry.values()))


def count_shells(mesh):
    """Number of connected components ('patches'). Returns None when too big to scan."""
    if len(mesh.faces) > DIAG_FACE_LIMIT:
        return None
    try:
        return len(mesh.split(only_watertight=False))
    except Exception:
        return None


def count_boundary_edges(mesh):
    """Edges used by exactly one triangle — the open seams of shell soup."""
    if len(mesh.faces) > DIAG_FACE_LIMIT:
        return None
    try:
        edges = mesh.edges_unique
        counts = np.bincount(mesh.edges_unique_inverse)
        return int((counts == 1).sum())
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src")
    ap.add_argument("outdir")
    ap.add_argument("--height", default="150", help="target height in mm, or 'auto' to keep units")
    ap.add_argument("--up", default="auto", choices=["auto", "y", "z"], help="which axis is up in the source")
    ap.add_argument("--name", default="model", help="file name stem")
    ap.add_argument("--wall", type=float, default=1.2,
                    help="wall thickness in mm used for the material estimate (default 1.2)")
    ap.add_argument("--density", type=float, default=1.24,
                    help="filament density in g/cm3 (default 1.24 = PLA)")
    ap.add_argument("--json", dest="json_path", default=None,
                    help="also write the measurements as JSON")
    args = ap.parse_args()

    mesh = load_any(args.src)
    print(f"loaded: {len(mesh.vertices):,} verts / {len(mesh.faces):,} faces")

    up = args.up
    if up == "auto":
        up = UP_BY_EXT.get(os.path.splitext(args.src)[1].lower(), "z")
    if up == "y":
        mesh.apply_transform(trimesh.transformations.rotation_matrix(np.radians(90), [1, 0, 0]))
    print(f"up axis: {up} -> Z-up, size: {np.round(mesh.extents, 3).tolist()}")

    if str(args.height).lower() == "auto":
        scale = 1.0
    else:
        scale = float(args.height) / float(mesh.extents[2])
    mesh.apply_scale(scale)
    mesh.apply_translation([-mesh.bounds[0][0] - mesh.extents[0] / 2,
                            -mesh.bounds[0][1] - mesh.extents[1] / 2,
                            -mesh.bounds[0][2]])
    ext = mesh.extents
    print(f"scaled x{scale:.3f} -> {ext[0]:.1f} x {ext[1]:.1f} x {ext[2]:.1f} mm")
    print(f"footprint: {ext[0]:.1f} x {ext[1]:.1f} mm")

    # --- geometry: what the slicer will actually have to deal with ---------------
    watertight = bool(mesh.is_watertight)
    shells = count_shells(mesh)
    boundary = count_boundary_edges(mesh)
    area_mm2 = float(mesh.area)

    if shells is not None:
        note = f"shells={shells}" if shells > 1 else "shells=1"
        if boundary is not None:
            note += f"  open edges={boundary:,}"
        print(f"geometry: {note}  watertight={watertight}")
    else:
        print(f"geometry: watertight={watertight}  (too many triangles for a shell scan)")

    print(f"surface : {area_mm2 / 100:.1f} cm2")

    volume_cm3 = None
    if watertight:
        volume_cm3 = float(mesh.volume) / 1000.0
        print(f"volume  : {volume_cm3:.1f} cm3 (solid, mesh is closed)")
    else:
        wall_cm3 = area_mm2 * args.wall / 1000.0
        print("volume  : not computed — the mesh is open, so a signed volume would be fiction "
              "(holes and overlapping shells)")
        print(f"estimate: ~{wall_cm3:.0f} cm3 / ~{wall_cm3 * args.density:.0f} g "
              f"at {args.wall} mm walls, {args.density} g/cm3 — slicer is authoritative")

    if ext[0] > 220 or ext[1] > 220:
        print(f"WARNING : footprint {ext[0]:.0f} x {ext[1]:.0f} mm does not fit a 220x220 bed")

    os.makedirs(args.outdir, exist_ok=True)
    out = os.path.join(args.outdir, f"{args.name}_{int(float(args.height))}mm.stl")\
        if str(args.height).lower() != "auto" else os.path.join(args.outdir, f"{args.name}.stl")
    mesh.export(out)
    print(f"written {out} ({os.path.getsize(out) / 1024 / 1024:.1f} MB)")

    if not watertight:
        print("note: mesh is not watertight (holes / overlapping shells). "
              "Most slicers repair this; in Bambu Studio use right click -> Fix model.")
    if len(mesh.faces) < 20_000:
        print(f"note: only {len(mesh.faces):,} triangles — this is a low-poly mesh (a viewer LOD "
              "or the project's face limit). Detail survives through normal maps, but the "
              "silhouette will be faceted in print.")

    if args.json_path:
        payload = {
            "source": os.path.abspath(args.src),
            "stl": os.path.abspath(out),
            "height_mm": round(float(ext[2]), 2),
            "footprint_mm": [round(float(ext[0]), 2), round(float(ext[1]), 2)],
            "faces": int(len(mesh.faces)),
            "vertices": int(len(mesh.vertices)),
            "watertight": watertight,
            "shells": shells,
            "open_edges": boundary,
            "surface_cm2": round(area_mm2 / 100.0, 1),
            "volume_cm3": round(volume_cm3, 1) if volume_cm3 is not None else None,
            "material_estimate": None if volume_cm3 is not None else {
                "wall_mm": args.wall,
                "density_g_cm3": args.density,
                "volume_cm3": round(area_mm2 * args.wall / 1000.0, 1),
                "grams": round(area_mm2 * args.wall / 1000.0 * args.density, 0),
            },
            "up_axis_in_source": up,
            "scale": round(scale, 4),
        }
        os.makedirs(os.path.dirname(os.path.abspath(args.json_path)), exist_ok=True)
        with open(args.json_path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
        print(f"written {args.json_path}")


if __name__ == "__main__":
    main()
