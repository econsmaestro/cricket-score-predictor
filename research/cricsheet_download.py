"""Download Cricsheet ball-by-ball archives into backtest_cache/ (git-ignored) and record checksums.

Run: python -m research.cricsheet_download                 # men's T20 + ODI
     python -m research.cricsheet_download --all           # also women's T20 + ODI
     python -m research.cricsheet_download odis_male_json.zip --force
Needs only `requests`; no database or app. Cricsheet data is ODC Attribution 1.0: credit Cricsheet
(https://cricsheet.org) when you publish anything derived from it. Do not commit the archives."""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import requests

CACHE_DIR = Path("backtest_cache")
BASE_URL = "https://cricsheet.org/downloads/"
MENS = ("t20s_male_json.zip", "odis_male_json.zip")
WOMENS = ("t20s_female_json.zip", "odis_female_json.zip")
MANIFEST = CACHE_DIR / "cricsheet_manifest.json"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(name, force=False):
    """Fetch one archive atomically; keep an existing copy unless force=True. Returns its path."""
    CACHE_DIR.mkdir(exist_ok=True)
    dest = CACHE_DIR / name
    if dest.exists() and not force:
        return dest
    tmp = dest.with_suffix(".zip.part")
    with requests.get(BASE_URL + name, stream=True, timeout=180, headers={"User-Agent": "cricpredict-research/1.0"}) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 16):
                f.write(chunk)
    tmp.replace(dest)
    return dest


def record(paths):
    """Write sizes, SHA-256 and download time so a later run can show exactly which snapshot it used."""
    manifest = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    for p in paths:
        manifest[p.name] = {"bytes": p.stat().st_size, "sha256": sha256(p),
                            "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "source": BASE_URL + p.name}
    MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True))
    return manifest


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("archives", nargs="*", help="archive names (default: men's T20 and ODI)")
    ap.add_argument("--all", action="store_true", help="include women's T20 and ODI")
    ap.add_argument("--force", action="store_true", help="re-download even if cached")
    args = ap.parse_args()
    names = args.archives or (MENS + (WOMENS if args.all else ()))
    paths = []
    for name in names:
        existed = (CACHE_DIR / name).exists() and not args.force
        p = download(name, args.force)
        paths.append(p)
        print(f"{'cached ' if existed else 'fetched'} {p} ({p.stat().st_size / 1e6:.1f} MB)")
    manifest = record(paths)
    for name in names:
        print(f"  {name}: sha256 {manifest[name]['sha256'][:16]}…")


if __name__ == "__main__":
    main()
