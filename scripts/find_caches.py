"""List browser profiles, their HTTP cache directories, and whether they are locking files.

Usage:
    python find_caches.py            # human table, freshest first
    python find_caches.py --json

Two extra columns decide whether the user has to close the browser at all:

  RUN   the browser process is alive (Chromium keeps a tray/background process, so
        "all windows closed" is not enough);
  LOCK  a cache file cannot be opened for reading — usually the same process.

Chromium keeps the *index* locked while payload files (`f_*`) stay readable, so an extract
often works with the browser open. Try it before asking the user to close anything; only
insist when the scan comes back short or locked entries are the ones you need.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime

HOME = os.path.expanduser("~")

# Executable path fragments -> browser name. Path-based matching matters: Yandex Browser
# ships as `browser.exe`, which says nothing, and guessing by exe name alone confuses it
# with any other generic "browser" binary.
EXE_PATTERNS = {
    "chrome.exe": "Chrome",
    "msedge.exe": "Edge",
    "brave.exe": "Brave",
    "vivaldi.exe": "Vivaldi",
    "opera.exe": "Opera",
    "chromium.exe": "Chromium",
    "browser.exe": "Yandex",   # Yandex Browser ships under this generic name
    "firefox.exe": "Firefox",
}
PATH_PATTERNS = [
    ("google\\chrome", "Chrome"),
    ("microsoft\\edge", "Edge"),
    ("yandex", "Yandex"),
    ("bravesoftware", "Brave"),
    ("vivaldi", "Vivaldi"),
    ("opera", "Opera"),
    ("chromium", "Chromium"),
    ("mozilla\\firefox", "Firefox"),
]


def chromium_roots():
    """(browser name, profile root) for the Chromium family."""
    if sys.platform.startswith("win"):
        local = os.environ.get("LOCALAPPDATA", "")
        roamin = os.environ.get("APPDATA", "")
        return [
            ("Chrome", os.path.join(local, "Google", "Chrome", "User Data")),
            ("Edge", os.path.join(local, "Microsoft", "Edge", "User Data")),
            ("Yandex", os.path.join(local, "Yandex", "YandexBrowser", "User Data")),
            ("Brave", os.path.join(local, "BraveSoftware", "Brave-Browser", "User Data")),
            ("Vivaldi", os.path.join(local, "Vivaldi", "User Data")),
            ("Chromium", os.path.join(local, "Chromium", "User Data")),
            ("Opera", os.path.join(roamin, "Opera Software", "Opera Stable")),
            ("Opera GX", os.path.join(roamin, "Opera Software", "Opera GX Stable")),
        ]
    if sys.platform == "darwin":
        app = os.path.join(HOME, "Library", "Application Support")
        return [
            ("Chrome", os.path.join(app, "Google", "Chrome")),
            ("Chrome Canary", os.path.join(app, "Google", "Chrome Canary")),
            ("Edge", os.path.join(app, "Microsoft Edge")),
            ("Brave", os.path.join(app, "BraveSoftware", "Brave-Browser")),
            ("Vivaldi", os.path.join(app, "Vivaldi")),
            ("Chromium", os.path.join(app, "Chromium")),
            ("Opera", os.path.join(app, "com.operasoftware.Opera")),
            ("Yandex", os.path.join(app, "Yandex", "YandexBrowser")),
        ]
    return [
        ("Chrome", os.path.join(HOME, ".config", "google-chrome")),
        ("Chrome (beta)", os.path.join(HOME, ".config", "google-chrome-beta")),
        ("Chromium", os.path.join(HOME, ".config", "chromium")),
        ("Edge", os.path.join(HOME, ".config", "microsoft-edge")),
        ("Brave", os.path.join(HOME, ".config", "BraveSoftware", "Brave-Browser")),
        ("Vivaldi", os.path.join(HOME, ".config", "vivaldi")),
        ("Opera", os.path.join(HOME, ".config", "opera")),
        ("Yandex", os.path.join(HOME, ".config", "yandex-browser")),
    ]


def firefox_roots():
    if sys.platform.startswith("win"):
        base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Mozilla", "Firefox", "Profiles")
        roam = os.path.join(os.environ.get("APPDATA", ""), "Mozilla", "Firefox", "Profiles")
        return [p for p in (base, roam) if os.path.isdir(p)]
    if sys.platform == "darwin":
        return [os.path.join(HOME, "Library", "Caches", "Firefox", "Profiles")]
    return [os.path.join(HOME, ".cache", "mozilla", "firefox")]


def dir_size_mb(path):
    total = 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total / 1024 / 1024


def running_browsers():
    """Set of browser names whose process is alive; None when detection failed."""
    try:
        if sys.platform.startswith("win"):
            ps = ("Get-CimInstance Win32_Process | ForEach-Object { "
                  "$_.Name + '|' + $_.ExecutablePath }")
            out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                                 capture_output=True, text=True, timeout=25).stdout
            names = set()
            ignore = {"msedgewebview2.exe", "chrome_proxy.exe", "crashpad_handler.exe",
                      "elevation_service.exe", "notification_helper.exe"}
            for line in out.splitlines():
                name, _, path = line.partition("|")
                exe = name.strip().lower()
                if exe in ignore:
                    continue
                low = path.strip().lower()
                mapped = None
                for frag, browser in PATH_PATTERNS:
                    if frag in low:
                        mapped = browser
                        break
                if not mapped and exe in EXE_PATTERNS:
                    mapped = EXE_PATTERNS[exe]
                if mapped:
                    names.add(mapped)
            return names
        out = subprocess.run(["ps", "-axo", "comm="], capture_output=True, text=True,
                             timeout=15).stdout
        names = set()
        for line in out.splitlines():
            low = line.strip().lower()
            for frag, browser in PATH_PATTERNS:
                if frag.replace("\\", "/") in low:
                    names.add(browser)
        return names
    except Exception:
        return None


def cache_locked(path):
    """True when a cache file exists but cannot be opened for reading."""
    probes = [os.path.join(path, "index")]
    probes += [os.path.join(path, f"data_{i}") for i in range(4)]
    try:
        probes += [os.path.join(path, f) for f in os.listdir(path) if f.startswith("f_")][:3]
    except OSError:
        pass
    for p in probes:
        if not os.path.isfile(p):
            continue
        try:
            with open(p, "rb"):
                pass
        except OSError:
            return True
    return False


def scan(running=None):
    found = []
    for browser, root in chromium_roots():
        if not os.path.isdir(root):
            continue
        profiles = []
        if os.path.basename(root).endswith("User Data") or browser in ("Opera", "Opera GX"):
            profiles = [root]
        try:
            entries = os.listdir(root)
        except OSError:
            continue
        for name in entries:
            p = os.path.join(root, name)
            if os.path.isdir(p) and (name == "Default" or name.startswith("Profile")):
                profiles.append(p)
        for prof in profiles:
            for rel in (("Cache", "Cache_Data"), ("Cache",), ("cache",)):
                cache = os.path.join(prof, *rel)
                if os.path.isdir(cache) and any(
                        os.path.isfile(os.path.join(cache, f)) for f in os.listdir(cache)):
                    found.append({
                        "browser": browser,
                        "kind": "chromium",
                        "profile": os.path.basename(prof),
                        "path": cache,
                        "size_mb": round(dir_size_mb(cache), 1),
                        "last_write": datetime.fromtimestamp(
                            os.path.getmtime(cache)).strftime("%Y-%m-%d %H:%M"),
                        "running": (browser in running) if running is not None else None,
                        "locked": cache_locked(cache),
                    })
                    break

    for base in firefox_roots():
        if not os.path.isdir(base):
            continue
        for name in os.listdir(base):
            prof = os.path.join(base, name)
            if not os.path.isdir(prof):
                continue
            cache = os.path.join(prof, "cache2")
            if os.path.isdir(cache):
                found.append({
                    "browser": "Firefox",
                    "kind": "firefox",
                    "profile": name,
                    "path": cache,
                    "size_mb": round(dir_size_mb(cache), 1),
                    "last_write": datetime.fromtimestamp(
                        os.path.getmtime(cache)).strftime("%Y-%m-%d %H:%M"),
                    "running": ("Firefox" in running) if running is not None else None,
                    "locked": cache_locked(cache),
                })

    found.sort(key=lambda x: x["last_write"], reverse=True)
    return found


def flag(value):
    if value is None:
        return "?"
    return "yes" if value else "no"


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    running = running_browsers()
    rows = scan(running)
    if args.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return
    if not rows:
        print("No browser caches found.")
        return
    print(f"{'BROWSER':<12} {'PROFILE':<10} {'SIZE':>8}  {'LAST WRITE':<17} "
          f"{'RUN':<5}{'LOCK':<5} PATH")
    for r in rows:
        print(f"{r['browser']:<12} {r['profile']:<10} {r['size_mb']:>7.0f}M  "
              f"{r['last_write']:<17} {flag(r['running']):<5}{flag(r['locked']):<5} {r['path']}")
    print("\nPick the profile whose LAST WRITE matches when the user looked at the model.")
    print("RUN=no/LOCK=no -> extract now. LOCK=yes -> payload files may still be readable;")
    print("try the scan first and only then ask the user to close the browser.")


if __name__ == "__main__":
    main()
