# Browser caches: where the model actually lives

Every WebGL viewer must download the mesh before it can draw it. The download goes into
the browser's HTTP cache, which is a content-addressed store: files are named by hash
(`f_009a5c`, `data_3`), not by URL. That is why renaming or grepping by extension finds
nothing — you have to scan bytes.

## Locations

Chromium family — `<profile>/Cache/Cache_Data` (new format) or `<profile>/Cache`
(older). `find_caches.py` probes all of these:

| Browser | Windows | macOS |
| --- | --- | --- |
| Chrome | `%LOCALAPPDATA%\Google\Chrome\User Data\<Profile>` | `~/Library/Application Support/Google/Chrome/<Profile>` |
| Edge | `%LOCALAPPDATA%\Microsoft\Edge\User Data\<Profile>` | `~/Library/Application Support/Microsoft Edge/<Profile>` |
| Yandex | `%LOCALAPPDATA%\Yandex\YandexBrowser\User Data\<Profile>` | `~/Library/Application Support/Yandex/YandexBrowser/<Profile>` |
| Brave | `%LOCALAPPDATA%\BraveSoftware\Brave-Browser\User Data\<Profile>` | `~/Library/Application Support/BraveSoftware/Brave-Browser/<Profile>` |
| Vivaldi | `%LOCALAPPDATA%\Vivaldi\User Data\<Profile>` | `~/Library/Application Support/Vivaldi/<Profile>` |
| Opera | `%APPDATA%\Opera Software\Opera Stable` | `~/Library/Application Support/com.operasoftware.Opera` |
| Chromium | `%LOCALAPPDATA%\Chromium\User Data\<Profile>` | `~/Library/Application Support/Chromium/<Profile>` |

Linux: `~/.config/google-chrome/<Profile>/Cache/Cache_Data`, `~/.config/chromium`,
`~/.config/microsoft-edge`, `~/.config/BraveSoftware/Brave-Browser`, `~/.config/vivaldi`.

Firefox: `<profile>/cache2` — `%LOCALAPPDATA%\Mozilla\Firefox\Profiles\<p>\cache2` on
Windows, `~/Library/Caches/Firefox/Profiles/<p>/cache2` on macOS,
`~/.cache/mozilla/firefox/<p>/cache2` on Linux. Entries are `mozLz4` compressed, so
`extract_assets.py` will not see them; use the console fallback in
`sources-and-console.md`, or Firefox's `about:cache` page.

Safari: `~/Library/Caches/com.apple.Safari` — opaque format, console fallback only.

## Formats

**Simple cache (current Chromium).** Index in `index`, payload in `data_0…data_3` plus
standalone `f_xxxxxx` files for large entries. When the header survives, a standalone entry
starts with:

```
uint64 magic 0xFCFB6D1BA7725C30
uint32 version
uint32 key_length          <- URL length
uint64 key_hash
char   key[key_length]     <- the URL, plain text
...    HTTP headers, then the body, then an "EOF" record
```

`extract_assets.py` reads the key when it is there and finds the body by magic, so padding
and metadata never confuse it.

**Block file (old Chromium).** Everything lives inside `data_0…data_3`, four 32 MB files.
Scanning them byte-wise works; offsets are reported in `report.json`.

**Yandex Browser is different, in two ways that matter:**

1. Payload often starts at offset 0 — no entry header at all. `report.json` then has
   `"url": null` for every hit, no matter how the file is parsed.
2. The index stores hashes without keys. On a real 433 MB profile, `index` and `data_*`
   contained **zero** occurrences of `http`; a byte scan of the whole `Cache_Data` for the
   model id found nothing. So the file → URL mapping cannot be recovered on this browser.

Consequence: do not build a workflow that depends on URLs. Identify candidates visually with
`contact_sheet.py`, and take provenance (URL, model name, task id) from the user or from
`Sync Data/LevelDB`, which does keep visited page URLs.

## Locking — real, but narrower than it looks

While the browser runs, Chromium keeps `index` and sometimes `data_*` open without sharing,
so those reads fail with `Permission denied`. Payload entries (`f_*`) are usually still
readable: on the test machine the browser was running (24 processes) and the whole scan
succeeded — 5 head files were skipped, all 10 models were extracted.

So: run `find_caches.py`, read `RUN`/`LOCK`, and try the scan. Ask the user to close the
browser only when `LOCK=yes` **and** the result looks incomplete or a specific entry you need
is the locked one. Closing it is still the cleanest option when it is easy for the user.

On Windows, match processes by executable path, not by name: Yandex Browser ships as
`browser.exe`, and `tasklist | findstr chrome` misses it. `find_caches.py` does this.

Never move, delete or "repair" the user's profile. Copy what you need into a working
directory and read from the copy.
