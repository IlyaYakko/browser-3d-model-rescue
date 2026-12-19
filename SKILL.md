---
name: browser-3d-model-rescue
description: Recover a 3D model that a website only lets you preview, by pulling the asset out of the browser's HTTP cache, then decoding meshopt/quantized glTF, exporting a print-ready STL, rendering previews, building a local viewer, and salvaging the original prompt and reference art. Use this whenever a user can rotate a model in the browser but cannot download or export it, mentions Tripo / Meshy / Rodin / Sketchfab / Spline style previews, asks to "get the model out of the cache", wants a .glb or .stl of something they generated online, or needs a printable version of an online 3D preview — even if they never say the word "cache". Also use it when a folder already contains a GLB and needs the print/preview/viewer bundle.
license: MIT
---

# Browser 3D Model Rescue

Turn "I can look at it but I can't download it" into a folder with a textured model, a
printable STL, preview images, a double-click viewer and the original sources.

Typical case: an AI 3D service renders your model in WebGL and asks for a paid plan to
export. The viewer still has to *download* the mesh to draw it, so the asset is already on
disk — inside the browser cache. This skill finds it, decodes it and packages it.

All paths below are relative to this skill's directory.

## What the user gets

```
<model-name> (<Service>)/
├── model_color.glb        textured model, opens in Blender / Windows 3D Viewer
├── model_data.js          same model, base64 — lets viewer.html open by double click
├── model_150mm.stl        print-ready, Z-up, on the bed
├── geometry.json          measured numbers behind README.txt
├── preview_color.png      straight front view, textured
├── preview_color_6.png    6-view collage, textured
├── preview_white.png      straight front view, clay (no texture)
├── preview_white_6.png    6-view collage, clay
├── textures/              baseColor, ORM, normal (per asset, if embedded)
├── sources/               prompt.txt, reference image, page dump, candidate sheet
├── viewer.html            double-click viewer, no server needed
└── README.txt             everything above, generated from measurements
```

`references/expected-output.md` has a filled example with real numbers.

## Workflow

Keep intermediates in `work/` next to the deliverable, never inside it. Clean up at the end.

### 0. Ask only what you cannot find out

Run `python scripts/find_caches.py` before interviewing the user. The `RUN` and `LOCK`
columns usually answer the browser question on the spot, and they are more reliable than
asking: a user who "closed all windows" often still has a tray process.

The old advice to always close the browser is too strict. Chromium locks its `index` but
leaves payload entries (`f_*`) readable, so extraction usually works while it runs. Ask the
user to close the browser only when the scan comes back short and `LOCK=yes`.

What you still need from the user:

1. **Which browser / profile** — confirm from the cache table (freshest `LAST WRITE`).
2. **The tab URL** — it names the service and the model id, and later becomes provenance
   in `README.txt`. If they don't have it, the service name is enough.
3. **Target print height** — 150 mm suits character figures; ask when the object is a mug,
   a part or a building, and always report the footprint so it can be checked against the
   print bed.

Wording for these questions: `references/dialogue.md`.

### 1. Find the cache

```bash
python scripts/find_caches.py            # table with RUN / LOCK
python scripts/find_caches.py --json
```

Pick the profile whose `LAST WRITE` matches when the user was looking at the model.
`references/browsers.md` has per-browser paths, cache formats and the Yandex caveat.

### 2. Extract the assets

```bash
python scripts/extract_assets.py --cache "<cache dir>" --out ./work/extracted --extract-textures
```

Scans Chromium simple-cache entries and legacy `data_*` blocks by content magic, not by
name. Writes candidates plus `report.json`. Ranking is glTF first, then FBX/OBJ/STL/ZIP,
largest first. `--min-size 64` (KB) is the default; lower it to 16 if nothing turns up.

### 3. Identify the model (any time there is more than one candidate)

Cache file names and sizes say nothing about content, and URLs are often gone — Yandex
Browser stores no keys in its index at all. Do not guess from the biggest file.

```bash
python scripts/contact_sheet.py --dir ./work/extracted --out ./work/contact_sheet.png
```

It renders every GLB with three.js in a headless browser — meshopt included — into one
labelled grid, then prints a numbered list of files. Show the image to the user and ask
which one is theirs by number. This turns a guessing game into one glance, and it is the
only reliable identification method when the cache has no URLs.

### 4. Check what you actually got

```bash
python scripts/glb_info.py ./work/extracted/<model>.glb
```

Read the triangle count before promising anything. Many services stream a decimated mesh to
the viewer, and some also let the project define its own face limit — Tripo publishes both
3.5 k and 2 M triangle projects. Either way a low count means a faceted print, and the detail
you see on screen comes from normal maps, not geometry.

So do not assert "this is a viewer LOD" on the triangle count alone. Check the project's
generation settings when the page exposes them (`fetch_page_meta.py` reports a face limit when
it is unambiguous), and otherwise say what is certain: the mesh is low-poly, the silhouette
will be faceted, and an export may not be richer. Rule of thumb: under ~20 k triangles is
low-poly; 300 k–3 M is export quality.

### 5. Decode meshopt and quantization

```bash
python scripts/decode_glb.py ./work/extracted/<model>.glb --out ./out/model_color.glb
```

Many services ship `EXT_meshopt_compression` + `KHR_mesh_quantization`. These are legal
glTF that three.js reads and Python loaders do not, so `decode_glb.py` runs
`npx @gltf-transform/cli copy` and `dequantize`, then verifies the result. Needs Node 18+
once (npx downloads the CLI). If Node is missing, stop and tell the user — do not hand over
a half-broken file. `references/pipeline.md` explains what each extension does.

### 6. Print-ready STL, with honest numbers

```bash
python scripts/to_stl.py ./out/model_color.glb ./out --height 150 --name model \
       --json ./out/geometry.json
```

- detects the up axis (glTF is Y-up, printing is Z-up) and sits the model on the bed;
- centres in XY, scales to `--height` mm (`auto` keeps the original size);
- writes one full-detail STL and prints footprint, shell count, open edges, surface area;
- computes solid volume **only when the mesh is closed**. AI meshes are shell soup, and a
  signed volume on an open surface is fiction: the test backpack "measured" 1 105 cm³
  (~1.4 kg of PLA) for a print that needs ~200 g. For open meshes the script prints the
  surface area and a wall-based material estimate instead.

Never decimate. A simplifier collapses edges per patch and the seams split open: the model
looks cracked even though the triangle count dropped nicely. Keep the full mesh.

If the footprint is larger than the user's bed, report it and let them choose a height;
never silently rescale.

### 7. Viewer and previews

```bash
python scripts/make_viewer.py ./out/model_color.glb ./out --title "Name" \
       --bake-from ./work/extracted/<model>.glb
python scripts/render_previews.py ./out --model model_color.glb
node scripts/check_viewer.js ./out/viewer.html --screenshot ./out/_check.png
```

`make_viewer.py` writes `viewer.html` + `model_data.js`. Bake from the **original**
compressed file when you still have it (`--bake-from`): the page decodes meshopt itself, so
the baked model stays ~26 MB instead of ~85 MB. The page works over http, from `file://`,
and with drag-and-drop. Never make the user start a server.

`render_previews.py` renders with three.js in a **headless** browser, so the pictures match
what the site showed. It checks the three.js CDN first and fails fast instead of hanging for
four minutes. Do not open tabs on the user's screen unless they ask.

`check_viewer.js` is the acceptance test: it opens the page through the DevTools protocol and
prints `STATUS: Ready` only when the model really loaded. Run it before telling the user the
viewer works.

### 8. Sources: prompt, tags, reference art (optional)

Start with the public project page — it is the cheapest source and usually the richest. The
user's tab URL is all you need; studio pages frequently publish schema.org JSON-LD with the
original prompt, keywords, author, date and a display render:

```bash
python scripts/fetch_page_meta.py "<tab url>" --out ./out/sources
```

This costs one HTTP request, needs no session and works while the browser is open. It also
gives `sources/reference.webp`, which is the picture the user saw.

If that returns nothing (client-side rendering, login wall, no JSON-LD), try the cache — but
expect little, prompts usually travel through an authenticated API:

```bash
python scripts/scan_for_sources.py --cache "<cache dir>" --task <model id>
```

Last resort, when the user is willing to open the page: `assets/collect_page_sources.js`, then

```bash
python scripts/parse_sources.py <dump.json> --out ./out/sources
```

A missing prompt is not a failure — say it plainly and move on. What matters is that you
tried the public page before asking the user for anything.


### 9. Report, README, cleanup

```bash
python scripts/write_readme.py ./out --name "Name" --service "Tripo Studio" \
       --url "<tab url>" --task <model id> --geometry ./out/geometry.json \
       --prompt ./out/sources/prompt.txt
```

The README is generated from `geometry.json`, so print settings cannot drift from the
measurements. Then finish with a short message like the one in `references/dialogue.md` and
delete `work/`, temp browser profiles and render dumps. The user should be left with the
deliverable folder only.

## Rules

- Never modify, move or delete the user's browser profile. Copy, never move.
- Try the scan before asking the user to close the browser; `RUN`/`LOCK` tell you whether it
  is actually necessary.
- Never quote a solid volume for a non-watertight mesh. Report footprint and area, and say
  that the slicer is the authority.
- Say when the mesh is low-poly, and separate what you know from what you guess: a faceted
  silhouette is certain; "viewer LOD" versus "project face limit" is not, unless the page
  shows the generation settings.
- Do not claim a model is printable before `to_stl.py` printed its footprint.
- Keep `model_color.glb` — it is the artefact; the STL is a derivative.
- If the mesh is open or has holes, say so and point at the slicer's repair ("Fix model" in
  Bambu Studio). Do not silently "fix" geometry you cannot verify.
- These are the user's own assets. Do not help extract content they have no rights to.

## References

- `references/browsers.md` — cache paths per browser/OS, formats, what is actually locked.
- `references/pipeline.md` — meshopt/quantization, STL math, why previews use three.js.
- `references/troubleshooting.md` — locked cache, empty scan, blank renders, LOD, volumes.
- `references/expected-output.md` — two filled examples (high-poly and preview-LOD).
- `references/dialogue.md` — wording for questions, progress and the final report.
- `references/sources-and-console.md` — public page → cache → console, in that order.
