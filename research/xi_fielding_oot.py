"""Public-data fielding index for each XI, and a chronological (out-of-time) test of whether it helps.

Run: python -m research.xi_fielding_oot --format mens_t20 --train-start 2016-01-01 --test-start 2025-01-01
Needs the archives from `python -m research.cricsheet_download`. Writes to generated-artifacts/fielding/xi_oot/ (git-ignored).

1. Per-fielder tallies. From every dismissal that names a fielder: catches (kind 'caught'), run-out involvements
   ('run out', every named fielder) and stumpings, credited only to players in that side's XI (named substitutes are excluded).
2. XI fielding index, built strictly from EARLIER dates. Each player's per-match rate for each event type is shrunk towards the
   league rate (K pseudo-matches); the index is the sum over the XI of (shrunk rate - league rate). Positive = a side whose
   players historically took part in more dismissals than average.
3. Out-of-time test. Baseline = the current production engine (it already contains the hand-assigned team fielding rating),
   replayed on every eligible first innings. The index is added as a residual correction x = index * (overs remaining / overs):
   the coefficient is fitted on the training window only and scored on later matches, for runs and wickets separately, with
   a paired bootstrap over matches.

Limits, stated plainly: Cricsheet records successful dismissals only, so there is no opportunity denominator. The index also reflects bowling quality, wicketkeeping and
the batters' shot selection, not fielding skill alone. The production engine's own priors (player and venue tables) are not
timestamp-frozen, so the baseline is not a clean out-of-time model; only the fielding add-on is evaluated chronologically."""
import argparse
import json
import random
import statistics
import time
import zipfile
from collections import defaultdict
from pathlib import Path

from backtest_data import CACHE_DIR, FORMATS

OUT = Path("generated-artifacts/fielding/xi_oot")
K = 30  # shrinkage pseudo-matches
EVENTS = ("catch", "runout", "stump")
BOWLER_KINDS = {"bowled", "caught", "lbw", "stumped", "caught and bowled", "hit wicket"}


def read_archive(path, match_type, gender):
    """Matches of one match type and gender from a raw archive (all innings, all dismissals), oldest first."""
    matches = []
    with zipfile.ZipFile(path) as zf:
        for name in zf.namelist():
            if not name.endswith(".json"):
                continue
            data = json.loads(zf.read(name))
            info = data["info"]
            if info.get("match_type") != match_type or info.get("gender") != gender:
                continue
            people = info.get("registry", {}).get("people", {})
            events = defaultdict(lambda: defaultdict(lambda: [0, 0, 0, 0]))  # team -> player id -> catches, run-outs, stumpings, wickets as bowler
            for inn in data.get("innings", []):
                batting = inn["team"]
                fielding = next((t for t in info["teams"] if t != batting), None)
                if fielding is None:
                    continue
                for over in inn.get("overs", []):
                    for d in over["deliveries"]:
                        for w in d.get("wickets", []):
                            if w["kind"] in BOWLER_KINDS:
                                events[fielding][people.get(d["bowler"], d["bowler"])][3] += 1
                            slot = {"caught": 0, "run out": 1, "stumped": 2}.get(w["kind"])
                            if slot is None:
                                continue
                            for fl in w.get("fielders", []):
                                if fl.get("substitute") or "name" not in fl:
                                    continue
                                events[fielding][people.get(fl["name"], fl["name"])][slot] += 1
            xi = {t: [people.get(p, p) for p in ps] for t, ps in info.get("players", {}).items()}
            matches.append({"match_id": name[:-5], "date": str(info["dates"][0]), "teams": info["teams"], "xi": xi, "events": events})
    matches.sort(key=lambda m: (m["date"], m["match_id"]))
    return matches


def read_matches(fmt):
    cfg = FORMATS[fmt]
    return read_archive(CACHE_DIR / cfg["archive"], cfg["type"], cfg["gender"])


def build_indices(matches, k=K):
    """Walk forward in time; return ({(match_id, team): (fielding index, bowling index)}, coverage, tallies), using only earlier dates.

    Fielding index: sum over the XI of the shrunk per-match rates of catches, run-out involvements and stumpings, minus the league rate.
    Bowling index (a control, not a fielding measure): the same for wickets taken as the bowler. Strong bowling attacks create catches."""
    n = defaultdict(int)
    tot = defaultdict(lambda: [0, 0, 0, 0])
    league = [0, 0, 0, 0]
    league_pm = 0
    index, coverage = {}, {}
    i = 0
    while i < len(matches):
        j = i
        while j < len(matches) and matches[j]["date"] == matches[i]["date"]:
            j += 1
        day = matches[i:j]
        lr = [league[e] / league_pm if league_pm else 0.0 for e in range(4)]
        for m in day:
            for team, players in m["xi"].items():
                fi, bi, seen = 0.0, 0.0, 0
                for p in players:
                    seen += n[p] >= 10
                    fi += sum((tot[p][e] + k * lr[e]) / (n[p] + k) - lr[e] for e in range(3))
                    bi += (tot[p][3] + k * lr[3]) / (n[p] + k) - lr[3]
                index[(m["match_id"], team)] = (fi, bi)
                coverage[(m["match_id"], team)] = seen / max(1, len(players))
        for m in day:  # add this date's results only after scoring it
            for team, players in m["xi"].items():
                for p in players:
                    n[p] += 1
                    league_pm += 1
                    for e in range(4):
                        c = m["events"][team][p][e] if p in m["events"][team] else 0
                        tot[p][e] += c
                        league[e] += c
        i = j
    return index, coverage, {"players": len(n), "matches": len(matches), "league_rate_per_player_match": [league[e] / league_pm for e in range(4)],
                             "tallies": {p: {"matches": n[p], "catches": tot[p][0], "run_out_involvements": tot[p][1], "stumpings": tot[p][2], "wickets_as_bowler": tot[p][3]} for p in n}}


def baseline_rows(fmt, matches_by_id, start, archive_path=None):
    """Replay the production engine at every checkpoint of every eligible first innings from `start`."""
    from backtest import build_state_at_over
    from backtest_data import parse_matches
    from prediction import predict_score
    cfg = FORMATS[fmt]
    rows = []
    for m in parse_matches(match_format=fmt, archive_path=archive_path):
        if m["date"] < start or m["match_id"] not in matches_by_id:
            continue
        for cp in cfg["checkpoints"]:
            state = build_state_at_over(m, cp)
            if state.wickets_fallen >= 10:
                continue
            r = predict_score(state)
            rows.append({"match_id": m["match_id"], "date": m["date"], "fielding_team": m["fielding_team"], "cp": cp, "rem": (cfg["overs"] - cp) / cfg["overs"],
                         "pred_runs": r.predicted_final_score, "pred_wk": r.predicted_wickets,
                         "act_runs": m["actual_final_score"], "act_wk": m["actual_wickets"]})
    return rows


def fit_beta(rows, key_pred, key_act):
    sxx = sum(r["x"] ** 2 for r in rows)
    return sum(r["x"] * (r[key_act] - r[key_pred]) for r in rows) / sxx if sxx else 0.0


def mae(rows, pred, act, beta=0.0):
    return statistics.fmean(abs(r[act] - (r[pred] + beta * r["x"])) for r in rows)


def bootstrap(rows, pred, act, beta, b=2000, seed=7):
    by = defaultdict(list)
    for r in rows:
        by[r["match_id"]].append(r)
    ids = list(by)
    rnd = random.Random(seed)
    deltas = []
    for _ in range(b):
        sample = [r for mid in (rnd.choice(ids) for _ in ids) for r in by[mid]]
        deltas.append(mae(sample, pred, act, beta) - mae(sample, pred, act))
    deltas.sort()
    return deltas[int(0.025 * b)], deltas[int(0.975 * b)]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--format", default="mens_t20", choices=list(FORMATS))
    ap.add_argument("--train-start", default="2016-01-01")
    ap.add_argument("--test-start", default="2025-01-01")
    a = ap.parse_args()
    t0 = time.time()
    matches = read_matches(a.format)
    index, coverage, hist = build_indices(matches)
    print(f"{a.format}: {len(matches)} matches, {hist['players']} players, built index in {time.time() - t0:.0f}s", flush=True)
    by_id = {m["match_id"]: m for m in matches}
    rows = baseline_rows(a.format, by_id, a.train_start)
    print(f"replayed {len(rows)} baseline predictions in {time.time() - t0:.0f}s", flush=True)
    for r in rows:
        r["x"] = index[(r["match_id"], r["fielding_team"])][0] * r["rem"]
        r["cov"] = coverage[(r["match_id"], r["fielding_team"])]
    train = [r for r in rows if r["date"] < a.test_start]
    test = [r for r in rows if r["date"] >= a.test_start]
    out = {"format": a.format, "train_window": [a.train_start, a.test_start], "test_start": a.test_start, "shrinkage_K": K,
           "train_rows": len(train), "test_rows": len(test), "train_matches": len({r["match_id"] for r in train}), "test_matches": len({r["match_id"] for r in test}),
           "xi_players_with_10_prior_matches": round(statistics.fmean(r["cov"] for r in test), 3),
           "index_sd_matches": round(statistics.pstdev([v[0] for (mid, _t), v in index.items() if by_id[mid]["date"] >= a.test_start]), 3)}
    for label, pred, act in (("runs", "pred_runs", "act_runs"), ("wickets", "pred_wk", "act_wk")):
        beta = fit_beta(train, pred, act)
        lo, hi = bootstrap(test, pred, act, beta)
        base, adj = mae(test, pred, act), mae(test, pred, act, beta)
        out[label] = {"beta": round(beta, 4), "test_mae_baseline": round(base, 3), "test_mae_with_index": round(adj, 3), "delta_mae": round(adj - base, 4),
                      "delta_mae_95ci": [round(lo, 4), round(hi, 4)], "train_mae_baseline": round(mae(train, pred, act), 3), "train_mae_with_index": round(mae(train, pred, act, beta), 3)}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{a.format}.json").write_text(json.dumps(out, indent=2))
    top = sorted(hist["tallies"].items(), key=lambda kv: -(kv[1]["catches"] + kv[1]["run_out_involvements"] + kv[1]["stumpings"]))[:25]
    (OUT / f"{a.format}_top_fielders.json").write_text(json.dumps(top, indent=1))
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
