# Sources: the public page first, the console second

Order of attempts:

1. `fetch_page_meta.py "<url>"` — the public project page often carries the prompt, tags,
   author and a display render in schema.org JSON-LD. One request, no session, no console.
2. `scan_for_sources.py` — cheap cache scan; usually empty.
3. The console snippets below.

Use the console when the page has no metadata (client-side rendering), the user will not share
the URL, the cache was evicted, Firefox/Safari encryption blocks the scan, or the viewer
streams the mesh through a worker.

## 0. The public project page

```bash
python scripts/fetch_page_meta.py "https://studio.tripo3d.ai/3d-model/..." --out ./sources
```

It reads `application/ld+json` blocks (with `og:` / `<meta name="description">` as fallback),
writes `sources/metadata.json`, `sources/prompt.txt` and downloads `sources/reference.<ext>`.
On a real Tripo project this recovered the exact prompt, twelve tags, the author, the publish
date and the display render — none of which are in the HTTP cache.

If it says "no schema.org metadata", the page is probably rendered client-side; go to the
console. Do not spend a second request on a login wall — the same error message covers it.

## 1. List candidates

Paste in the console on the model page. Prints every loaded resource that could be a mesh.

```js
(() => {
  const skip = /\.(js|css|woff2?|ttf|svg|ico|map|png|jpe?g|gif|webp|avif|mp4|webm|mp3)(\?|#|$)/i;
  const urls = [...new Set(performance.getEntriesByType('resource').map(e => e.name))]
    .filter(u => /^https?:/i.test(u) && !skip.test(u));
  console.log(urls.length + ' candidates');
  urls.forEach(u => console.log(u));
})();
```

## 2. Grab the mesh by magic

Fetches each candidate, checks the first 4 bytes for `glTF`, downloads the real thing.
Works when the URL has no extension.

```js
(async () => {
  const skip = /\.(js|css|woff2?|ttf|svg|ico|map|png|jpe?g|gif|webp|avif|mp4|webm)(\?|#|$)/i;
  const urls = [...new Set(performance.getEntriesByType('resource').map(e => e.name))]
    .filter(u => /^https?:/i.test(u) && !skip.test(u));
  let found = 0;
  for (const u of urls) {
    try {
      const r = await fetch(u);
      if (!r.ok) continue;
      const b = await r.blob();
      if (b.size < 50000) continue;
      const h = new Uint8Array(await b.slice(0, 4).arrayBuffer());
      if (String.fromCharCode(...h) !== 'glTF') continue;
      const a = document.createElement('a');
      a.href = URL.createObjectURL(b);
      a.download = 'model_' + Date.now() + '.glb';
      document.body.appendChild(a); a.click(); a.remove();
      found++;
      console.log('saved', u, (b.size / 1048576).toFixed(2), 'MB');
    } catch (e) {}
  }
  if (!found) console.warn('no GLB among resources — try the fetch hook');
})();
```

## 3. Hook future requests

If the mesh loads inside a worker or only after an interaction, patch `fetch` first, then
rotate the model or switch projects.

```js
(() => {
  const of = window.fetch;
  window.fetch = async (...a) => {
    const r = await of(...a);
    try {
      const u = String(a[0]?.url ?? a[0]);
      if (/\.(glb|gltf|fbx|obj|stl)(\?|#|$)/i.test(u)) {
        const b = await r.clone().blob();
        if (b.size > 200000) {
          const el = document.createElement('a');
          el.href = URL.createObjectURL(b);
          el.download = decodeURIComponent(u.split(/[?#]/)[0].split('/').pop() || 'model.glb');
          document.body.appendChild(el); el.click(); el.remove();
          console.log('captured', u, (b.size / 1048576).toFixed(2), 'MB');
        }
      }
    } catch (e) {}
    return r;
  };
  console.log('hook installed — now interact with the viewer');
})();
```

## 4. Network tab alternative

For users who prefer clicking: DevTools → Network → check *Disable cache* → reload →
sort by Size → right-click the largest request → *Open in new tab* (downloads) or
*Copy link address* (send to you, fetch it with `python -c "import urllib.request..."`).

## After download

Continue with `decode_glb.py` — a browser-downloaded GLB is usually the same
meshopt-compressed file as the cached one.

One caveat: the page downloads the mesh it draws, which is often a preview LOD (a few
thousand triangles), not the export-quality asset. Capturing from the page does not raise
the resolution. If the user needs the full mesh, that comes from the site's export endpoint;
say so instead of promising that Plan B will deliver more detail.

