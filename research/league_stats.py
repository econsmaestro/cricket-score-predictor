"""Fielding-related descriptive statistics for every downloaded Cricsheet archive (leagues and match types).

Run: python -m research.cricsheet_download --leagues --types   # fetch the archives
     python -m research.league_stats                           # writes generated-artifacts/fielding/league_stats/
Counts only what Cricsheet records: dismissals and the fielders named on them. Nothing here measures chances, drops or saves."""
import csv
import json
import zipfile
from pathlib import Path

from research.cricsheet_download import CACHE_DIR, LEAGUES, LEAGUE_ARCHIVES, TYPE_ARCHIVES, MENS

OUT = Path("generated-artifacts/fielding/league_stats")
TYPE_LABELS = {"tests_json.zip": "Test matches", "mdms_json.zip": "Multi-day matches", "odis_json.zip": "One-day internationals",
               "odms_json.zip": "One-day matches (domestic)", "t20s_json.zip": "T20 internationals", "it20s_json.zip": "Non-official T20 internationals",
               "t20s_male_json.zip": "T20I (men's)", "odis_male_json.zip": "ODI (men's)"}


def label(name):
    return LEAGUES.get(name.removesuffix("_json.zip")) or TYPE_LABELS.get(name, name)


def scan(path):
    s = {"matches": 0, "first": "9999", "last": "0000", "male": 0, "female": 0, "types": {}, "deliveries": 0, "wickets": 0, "caught": 0, "caught_and_bowled": 0,
         "run_out": 0, "run_out_1_fielder": 0, "run_out_2plus": 0, "run_out_none": 0, "stumped": 0, "fielder_named": 0, "substitute_dismissals": 0, "reviews": 0}
    with zipfile.ZipFile(path) as zf:
        for name in zf.namelist():
            if not name.endswith(".json"):
                continue
            m = json.loads(zf.read(name))
            info = m["info"]
            s["matches"] += 1
            d0 = str(info["dates"][0])
            s["first"], s["last"] = min(s["first"], d0), max(s["last"], d0)
            s["male" if info.get("gender") == "male" else "female"] += 1
            s["types"][info.get("match_type", "?")] = s["types"].get(info.get("match_type", "?"), 0) + 1
            for inn in m.get("innings", []):
                for over in inn.get("overs", []):
                    for d in over["deliveries"]:
                        s["deliveries"] += 1
                        s["reviews"] += "review" in d
                        for w in d.get("wickets", []):
                            s["wickets"] += 1
                            fl = [f for f in w.get("fielders", [])]
                            named = [f for f in fl if "name" in f]
                            s["fielder_named"] += bool(named)
                            s["substitute_dismissals"] += any(f.get("substitute") for f in named)
                            k = w["kind"]
                            if k == "caught":
                                s["caught"] += 1
                            elif k == "caught and bowled":
                                s["caught_and_bowled"] += 1
                            elif k == "stumped":
                                s["stumped"] += 1
                            elif k == "run out":
                                s["run_out"] += 1
                                s[("run_out_none", "run_out_1_fielder")[min(len(named), 1)] if len(named) < 2 else "run_out_2plus"] += 1
    return s


def main():
    archives = [p for p in LEAGUE_ARCHIVES + TYPE_ARCHIVES + MENS if (CACHE_DIR / p).exists()]
    archives = list(dict.fromkeys(archives))
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for name in archives:
        s = scan(CACHE_DIR / name)
        w = max(1, s["wickets"])
        rows.append({"archive": name, "competition": label(name), "matches": s["matches"], "first_match": s["first"], "last_match": s["last"],
                     "men_matches": s["male"], "women_matches": s["female"], "match_types": "; ".join(f"{k} {v}" for k, v in sorted(s["types"].items(), key=lambda kv: -kv[1])),
                     "deliveries": s["deliveries"], "wickets": s["wickets"], "catches": s["caught"], "caught_and_bowled": s["caught_and_bowled"], "stumpings": s["stumped"],
                     "run_outs": s["run_out"], "run_outs_two_or_more_fielders": s["run_out_2plus"], "run_outs_one_fielder": s["run_out_1_fielder"], "run_outs_no_fielder": s["run_out_none"],
                     "pct_wickets_with_fielder_named": round(100 * s["fielder_named"] / w, 1), "pct_fielder_dismissals_by_substitute": round(100 * s["substitute_dismissals"] / max(1, s["fielder_named"]), 1),
                     "reviews": s["reviews"], "wickets_per_match": round(s["wickets"] / max(1, s["matches"]), 1)})
        print(f"{label(name):<42}{s['matches']:>6} matches  {s['first']}..{s['last']}", flush=True)
    rows.sort(key=lambda r: -r["matches"])
    with open(OUT / "league_stats.csv", "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0]))
        wr.writeheader(); wr.writerows(rows)
    (OUT / "league_stats.json").write_text(json.dumps(rows, indent=1))
    print("wrote", OUT / "league_stats.csv")


if __name__ == "__main__":
    main()
