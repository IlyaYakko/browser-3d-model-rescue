# Browser 3D Model Rescue

A skill for agents: recover a 3D model that a website only lets you *look at*, then turn it
into something usable — textured GLB, print-ready STL, previews, a local viewer, and the
original prompt/reference art when the site keeps them.

Built for Tripo, Meshy, Rodin, Sketchfab-style previews: the viewer downloads the mesh to draw
it, so the asset is already on disk in the browser cache.

## What it does

1. Finds browser caches on Windows / macOS / Linux and reports which profile was used —
   plus whether the browser is running and which files it is locking.
2. Scans cache bytes for glTF / FBX / OBJ / PLY / STL / ZIP — names are meaningless there.
3. Renders every candidate GLB into one numbered **contact sheet** so the user can pick theirs
   by eye when the cache has no URLs.
4. Decodes `EXT_meshopt_compression` + `KHR_mesh_quantization` via glTF-Transform.
5. Exports STL: Z-up, on the bed, scaled to a target height, full detail (no decimation — it
   cracks multi-shell AI meshes). Reports footprint, shells, open edges, surface area, and
   solid volume **only when the mesh is closed**.
6. Builds a double-click viewer (`viewer.html`) with the model baked in, verified headless.
7. Renders four previews with three.js in a **headless** browser (no windows, no tabs).
8. Recovers the prompt, tags and reference art from the public project page (schema.org
   JSON-LD, plus the original input image when the SSR payload exposes it).
9. Generates `README.txt` from measurements, so print numbers cannot drift.

## Install

```text
~/.config/opencode/skills/browser-3d-model-rescue/SKILL.md   # OpenCode
~/.claude/skills/browser-3d-model-rescue/SKILL.md            # Claude Code
.opencode/skills/browser-3d-model-rescue/SKILL.md            # per project
```

The skill ID is the directory name, `browser-3d-model-rescue`.

## Requirements

- Python 3.9+ with `numpy`, `trimesh`, `pillow`.
- Node.js 18+ — for `@gltf-transform/cli` (meshopt/quantization) and for the headless
  screenshot driver used by the contact sheet and previews.
- Any Chromium-based browser (Chrome, Edge, Yandex, Brave, Vivaldi, Opera) for rendering.
- Internet for three.js/glTF-Transform on first run.

```bash
pip install numpy trimesh pillow
```

## Quick start

```bash
python scripts/find_caches.py                     # RUN / LOCK tell you if closing is needed
python scripts/extract_assets.py --cache "<profile>/Cache/Cache_Data" \
       --out ./work/extracted --extract-textures
python scripts/contact_sheet.py --dir ./work/extracted --out ./work/contact_sheet.png
python scripts/glb_info.py ./work/extracted/<model>.glb          # LOD check
python scripts/decode_glb.py ./work/extracted/<model>.glb --out ./out/model_color.glb
python scripts/to_stl.py ./out/model_color.glb ./out --height 150 --name model \
       --json ./out/geometry.json
python scripts/make_viewer.py ./out/model_color.glb ./out --title "My model" \
       --bake-from ./work/extracted/<model>.glb
python scripts/render_previews.py ./out --model model_color.glb
node scripts/check_viewer.js ./out/viewer.html --screenshot ./out/_check.png
python scripts/fetch_page_meta.py "<project url>" --out ./out/sources
python scripts/write_readme.py ./out --name "My model" --service "Tripo Studio" \
       --geometry ./out/geometry.json --prompt ./out/sources/prompt.txt
```

## Layout

```
browser-3d-model-rescue/
├── SKILL.md                  agent instructions (workflow, rules, references)
├── scripts/
│   ├── find_caches.py        locate profiles, detect running/locked caches
│   ├── extract_assets.py     content-based extraction from cache entries
│   ├── contact_sheet.py      numbered grid of every candidate (headless three.js)
│   ├── page_shot.js          headless screenshot driver (DevTools protocol)
│   ├── glb_info.py           counts, textures, bbox, LOD warning
│   ├── decode_glb.py         meshopt + quantization -> plain glTF
│   ├── to_stl.py             print STL with honest measurements
│   ├── make_viewer.py        viewer.html + model_data.js
│   ├── render_previews.py    four preview images (headless three.js)
│   ├── check_viewer.js       acceptance test: is the viewer really ready
│   ├── fetch_page_meta.py    prompt/tags/reference from the public project page
│   ├── scan_for_sources.py   cheap prompt hunt in the cache
│   ├── parse_sources.py      console dump -> prompt/reference art
│   └── write_readme.py       README.txt from geometry.json
├── references/               browsers, pipeline, troubleshooting, dialogue, examples
├── assets/                   viewer, contact sheet and README templates, console snippet
└── evals/                    test prompts and assertions
```

## Notes

- The skill reads caches; it never writes to a browser profile.
- Chromium locks its index but usually leaves model payloads readable, so extraction often
  works with the browser open — the skill tries that before asking the user to close anything.
- It is meant to be run for the user's own content. Do not use it to take assets you have no
  rights to.
