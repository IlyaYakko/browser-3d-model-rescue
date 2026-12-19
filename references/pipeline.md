# The pipeline, and why each step exists

```
cache → extract_assets → contact_sheet* → decode_glb → to_stl → make_viewer
      → render_previews → write_readme
```

`*` only when the scan returns more than one plausible model.

## 1. Extraction is content-based

Cache files have no extensions. Object detection uses magic bytes:

| Asset | Magic |
| --- | --- |
| glTF binary | `glTF` + version 2 + length + `JSON` chunk |
| FBX binary | `Kaydara FBX Binary  \x00` |
| PLY | `ply\n` + `element` |
| ZIP / USDZ | `PK\x03\x04` |
| ASCII STL | `solid … facet normal` |
| OBJ | text with `v` and `f` lines |

The GLB header carries its own length, so extraction is exact — padding after the payload
cannot leak into the file.

But extraction tells you nothing about *which* model is which. Cache names are hashes, and
URLs are frequently gone; Yandex Browser stores no keys in its index at all. That is why the
pipeline has a visual identification step:

```
contact_sheet.py  ->  one PNG with every candidate, numbered
```

It loads each GLB with three.js in a headless browser (meshopt and all) and draws them into a
grid with per-cell scissor rendering, so a single WebGL context handles a dozen models. The
user points at a number; no guessing from file size, no opening tabs on their screen.

## 1b. Low triangle count: two explanations, one symptom

Triangle count from the cache can be low for two different reasons, and it is worth separating
them instead of guessing:

1. **The viewer streamed a decimated mesh.** Rotation stays smooth on huge models, so sites
   send a lighter mesh for interaction and keep the dense one for export.
2. **The project itself was generated with a small face limit.** Tripo, Meshy and others
   accept a face-count parameter; 3.5 k is a normal choice for game props. On one real project
   the page's own settings said `face_limit 3500` and the cached model had 3 235 triangles —
   the cache held essentially the whole asset, not a LOD.

The symptom is identical: the silhouette is faceted and normal maps do the visual work, which
is useless in a slicer. So report "low-poly, faceted print", name the triangle count, and only
say "preview LOD" when the generation settings confirm the project was denser. `glb_info.py`
flags anything under 20 k triangles; `fetch_page_meta.py` reports a face limit when the page
makes it unambiguous (pages that also list related projects often do not).


## 2. meshopt and quantization

Two extensions break naive loaders:

- `EXT_meshopt_compression` — buffer views are compressed; three.js decodes them with
  `MeshoptDecoder`, Python does not. Symptom: trimesh raises `IndexError` or returns
  nothing.
- `KHR_mesh_quantization` — positions/normals/UVs are stored as normalized integers.
  Symptom: a spiky, collapsed or inside-out mesh.

`glTF-Transform` handles both and is the reference implementation:

```bash
npx @gltf-transform/cli copy        in.glb tmp.glb   # meshopt -> plain buffers
npx @gltf-transform/cli dequantize  tmp.glb out.glb  # KHR_mesh_quantization -> float
```

`copy` is lossless; `dequantize` restores the integer attributes to float. Expect the
file to grow ~3x — a 20 MB meshopt file becomes ~65 MB of float data. That is normal.

Never skip `dequantize`: quantized meshes look right in three.js and wrong everywhere
else.

## 3. STL export

glTF is Y-up, slicers are Z-up, and glTF units are metres while slicers think in
millimetres. `to_stl.py` rotates, centres, sits the model on the bed (`min z = 0`) and
scales to `--height` mm.

One full-detail file is written.

### Why there is no decimation step

It looks like a free win: 1.96M triangles → 490k, same silhouette, 4x smaller. In practice
it cracks AI meshes. These models are "shell soup": hundreds of overlapping patches, with
~100k boundary edges where patches meet. A simplifier collapses edges independently inside
each patch, the shared border stops matching, and the seams open into visible slits. On the
example model the Euler characteristic went from −42 to −1347 — roughly 1300 new holes.

The damage is invisible in a turntable preview (the patches still overlap enough) and
obvious in the slicer, which is the worst possible moment to find out. So keep the full
mesh; 93 MB instead of 23 MB is not a problem for any modern slicer.

If the user really needs a lighter file: Blender → Decimate (Planar) with *Preserve
boundaries*, or the slicer's own reduction, then inspect the seams. Never ship a decimated
STL you have not looked at in the slicer's preview.

Report the footprint and surface area. A "giant" that is 300 mm wide will not fit a 220 mm
bed, and the user needs to know before they slice.

### Volume: only for closed meshes

`mesh.volume` is a signed sum over the surface. On a closed, outward-oriented mesh it is the
true solid volume. On AI shell soup it is meaningless — the test backpack came out at
1 105 cm³ (~1.4 kg of PLA) for a print that needs ~200 g, because the open patches and
inside-out normals add up to arbitrary numbers.

So `to_stl.py` gates on `is_watertight`:

- closed mesh → print solid volume in cm³;
- open mesh → print shell count, open-edge count, surface area, and a material estimate
  `area × wall_thickness × density` (2–8 % error against a slicer for shell-like objects,
  and explicitly labelled as an estimate).

A wrong number is worse than no number: the user budgets filament with it and only finds out
after a failed print.


## 4. Why three.js renders the previews

CPU rasterisers disagree with real glTF viewers on shading, winding and back-face
culling — a model can look perfect in the browser and patchy in a matplotlib render.
Rendering with three.js in a headless browser removes that class of argument entirely:
what the user sees on the site is what lands in `preview_*.png`.

### Lighting: always add an environment map

Without an IBL environment, `metalness` on a plain black background renders as black and
every textured model comes out noticeably darker than on the site. `shots.html` and the
viewer both build one:

```js
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.98;
```

Two knobs then matter for the colour pass: `metalness` and exposure. For cloth and
leather the material factor should be low (`0.2`), otherwise the coat reads as black
plastic. The clay pass is deliberately separate: white albedo `0xb4b4b4`, key light
`1.35`, environment `0.6`, exposure `0.92` — raise any of them and the model washes out
to flat white.

Auto-framing uses the bounding box:

```js
const dist = (maxExtent / 2) / Math.tan(fov / 2) * 1.15;
```

so tall, wide or tiny models all fit with a margin — no manual zoom per model.

## 5. Shell soup and z-fighting

AI meshes often consist of hundreds of overlapping textured patches. With back-face
culling (everything a normal viewer does) they render correctly; render both sides and
you get "mixed up textures". If a preview looks scrambled, suspect your renderer before
the file, and verify in the browser.

The same geometry is not watertight — 80k+ boundary edges are normal. Slicers cope; say
so instead of silently remeshing.

## 6. Textures

`baseColor` is the colour map. `ORM` packs occlusion/roughness/metallic into RGB.
`NormalGL` is the normal map. They are embedded in the GLB; `--extract-textures` in
`extract_assets.py` writes them to `textures/<asset-name>/`. The per-asset folder matters:
a flat `textures/` gets overwritten by every GLB in the scan, so the user ends up with maps
from the wrong model.
