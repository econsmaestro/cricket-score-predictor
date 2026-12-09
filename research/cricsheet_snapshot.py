"""Download every Cricsheet match (ball-by-ball JSON), split by gender and year, into data/cricsheet/ for committing to the repository.

Run: python -m research.cricsheet_snapshot            # men's and women's, every year Cricsheet lists
Layout: data/cricsheet/mens/<year>_male_json.zip, data/cricsheet/womens/<year>_female_json.zip, plus MANIFEST.json and README.md.
Per-year archives keep every file under GitHub's 100 MB limit (the all-matches men's archive is about 129 MB). Each zip holds one JSON file per match
(`<match_id>.json`) in Cricsheet's JSON format v1.x. Licence: ODC Attribution 1.0; keep the attribution to Cricsheet (https://cricsheet.org) and the notices in README.md."""
import argparse
import json
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path

from research.cricsheet_download import download, sha256

ROOT = Path("data/cricsheet")
SPLITS = {"mens": "male", "womens": "female"}
FIRST_YEAR = 2001


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    manifest = {"source": "https://cricsheet.org/downloads/", "licence": "Open Data Commons Attribution License 1.0 (ODC-By 1.0)", "files": {},
                "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    for folder, gender in SPLITS.items():
        total = 0
        for year in range(FIRST_YEAR, date.today().year + 1):
            name = f"{year}_{gender}_json.zip"
            try:
                path = download(name, a.force, ROOT / folder)
            except Exception as e:  # years with no matches for that gender simply do not exist
                if "404" in str(e):
                    continue
                raise
            with zipfile.ZipFile(path) as zf:
                ids = [n for n in zf.namelist() if n.endswith(".json")]
            total += len(ids)
            manifest["files"][f"{folder}/{name}"] = {"matches": len(ids), "bytes": path.stat().st_size, "sha256": sha256(path)}
        print(f"{folder}: {total} matches", flush=True)
        manifest[f"{folder}_matches"] = total
    (ROOT / "MANIFEST.json").write_text(json.dumps(manifest, indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
