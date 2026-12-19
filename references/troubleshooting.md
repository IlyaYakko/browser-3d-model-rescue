# Troubleshooting

## `Permission denied` / `being used by another process`

`find_caches.py` prints `RUN` and `LOCK` for every profile — read those first. Chromium
keeps `index` (and sometimes `data_*`) locked while running, but payload files `f_*` are
usually still readable: extraction often succeeds with the browser open. Try the scan before
interrupting the user; ask them to close the browser only if entries you need are locked or
the result looks incomplete.

On Windows, match by executable path. Yandex Browser is `browser.exe` and does not answer to
`findstr yandex`, so name-based checks report "closed" while it is running.

Do not defeat the lock with backup privileges; ask the user again.

## Ten models found, which one is the user's?

Normal for an active profile: a gallery session caches every model that was opened. URLs are
usually unavailable, and on Yandex they are unrecoverable (the index has no keys).

```bash
python scripts/contact_sheet.py --dir ./work/extracted --out ./work/contact_sheet.png
```

Show the picture, ask by number. Do not guess from size — the biggest file may be a
different character entirely.

## Scan returns nothing

1. Wrong profile — `find_caches.py`, pick the `last_write` that matches the visit.
2. Wrong site state — the model must have been *viewed*, not just generated. Reload the
   project page, wait for the viewer to draw.
3. Small asset — retry with `--min-size 16`.
4. Cache evicted — an old session may be gone. Use the console fallback.

## Only a thumbnail is found

Galleries cache 512 px previews. If the biggest hit is under ~200 KB, it is not the mesh: the
viewer loads the real asset only when the model is opened.

## Triangle count is suspiciously low (a few thousand)

That is the viewer LOD, not a broken pipeline. Tripo and friends stream a decimated mesh for
interaction; the export-quality mesh is generated server-side and never downloaded. Detail on
screen comes from normal maps, so previews look great while the print stays faceted. Say this
before the user prints, and mention that the full mesh requires the site's export.

`glb_info.py` warns automatically under 20 k triangles.

## Volume looks impossible

If the mesh is not watertight, `trimesh.volume` is a signed sum over an open surface — not a
volume. The test backpack reported 1 105 cm³ (~1.4 kg PLA) while needing ~200 g. `to_stl.py`
now refuses to print a solid volume for open meshes and reports surface area plus a
wall-based estimate instead. Never paste the old number into a README.

## `npx` fails or hangs

Needs Node 18+ and network for the first download. Behind a proxy set `HTTPS_PROXY`.
Pre-install once with `npm i -g @gltf-transform/cli` and call `gltf-transform` directly.

## STL looks cracked / full of slits

The mesh was decimated. AI models are made of hundreds of overlapping patches; a simplifier
opens the seams between them. Compare Euler numbers: the example model went from −42 to
−1347 after a 75% reduction. Re-export from the decoded GLB without decimation.

## Model imports as a flat spiky mess

Quantization was not removed, or the up axis is wrong. Check `extents` printed by `to_stl.py`;
if height is on X or Y, pass `--up z` / `--up y`.

## Previews are empty / black / page stuck on "Booting"

Three separate causes, in order of likelihood:

1. **No CDN** — `shots.html` and the contact sheet load three.js from jsdelivr. Both scripts
   now preflight it and exit with a clear message; if you are offline, vendor three.js and
   point the import map at the local copy.
2. **Wrong import path** — a typo in an import map or module path aborts the whole module and
   the page keeps showing its initial status forever. If `page_shot.js` prints `STATUS: Booting`
   until timeout, open the page's console output, not the model.
3. **WebGL in headless** — flags `--enable-unsafe-swiftshader --disable-gpu-sandbox` are
   already passed. If a locked-down browser refuses, pass `--browser` explicitly.

## Contact sheet cells are white or say "failed"

The model did not load: check the cell label, then run `glb_info.py` on that file. A file that
is not really a GLB (an HTML error page with a `glTF` string, for example) will render as an
error cell and be listed in the console output of the page.

## Previews are cropped

Auto-framing uses the bounding box; a model with a thin staff or antenna can still touch the
edge. The renderer keeps 15% margin — if it is still tight, raise the factor in `shots.html`
(`* 1.15`).

## Textures look scrambled

Almost always the renderer, not the file: rendering back faces of overlapping shells. Viewers
cull them. Confirm in the browser (`viewer.html`) before touching the asset.

## Preview colours differ from the site

The site may apply an environment map or a higher-res texture than the one in the cache.
`sRGB` + `ACESFilmic` in `shots.html` is a close neutral match.

## Nothing fits the print bed

Re-run `to_stl.py` with a smaller `--height`, or tell the user the real footprint and let
them decide. Never silently scale a model to fit.

## Prompt not found

Check the public project page first — `fetch_page_meta.py` reads the JSON-LD and on Tripo it
returns the exact prompt, tags, author and the display render. The HTTP cache is the wrong
place to look: prompts travel through an authenticated API, and a broad cache scan mostly
returns unrelated titles (130 of them on a real profile, zero prompts).

Only after the page comes up empty should you offer the console snippet, and a missing prompt
must not block delivery.
