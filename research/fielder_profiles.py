"""Per-fielder profiles from the Cricsheet snapshot: catching record and an adjusted 'runs conceded when he plays' effect, with honest uncertainty.

Run: python -m research.fielder_profiles            # reads data/cricsheet/{mens,womens}/*.zip, writes data/fielders/{mens,womens}_fielders.csv and data/fielders/README.md
WHAT THIS CAN AND CANNOT SAY. Cricsheet records only successful dismissals and the fielders named on them. It has no chances, drops, misfields, saves or fielder positions.
So there is no true "catch efficiency" (catches / catching chances) and no direct "runs saved". The columns are proxies and are named as such:
  catch_rate_index   catches per match (empirical-Bayes shrunk, 90% interval) relative to the average player of the same role (likely wicketkeepers are benchmarked separately).
  runs_vs_avg_per_20 adjusted effect on runs conceded per 20 overs when the player is in the fielding XI, versus an average XI player, controlling for venue, opposition
                     batting XI and each bowler's share of overs. Positive = fewer runs conceded. It mixes fielding with captaincy, wicketkeeping and any bowling not captured by
                     the overs-share control, and it is noisy: see the validation numbers in data/fielders/README.md before using it."""
import argparse
import csv
import json
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy import sparse
from scipy.stats import gamma
from sklearn.linear_model import Ridge

ROOT = Path("data/cricsheet")
OUT = Path("data/fielders")
CUTOFF = "2024-01-01"  # validation: fit before, test after
MIN_MATCHES = 30
KEEPER_STUMPINGS = 4


def load(gender):
    """All T20 and ODI matches of one gender: innings rows and per-player match tallies."""
    folder = ROOT / ("mens" if gender == "male" else "womens")
    innings, tallies, names = [], defaultdict(lambda: {"m": 0, "c": 0, "ro": 0, "st": 0, "bowl_balls": 0, "first": "9999", "last": "0000", "team_catches": 0}), defaultdict(Counter)
    for path in sorted(folder.glob("*.zip")):
        with zipfile.ZipFile(path) as zf:
            for name in zf.namelist():
                if not name.endswith(".json"):
                    continue
                d = json.loads(zf.read(name))
                info = d["info"]
                mt = info.get("match_type")
                if mt not in ("T20", "ODI") or info.get("gender") != gender or info.get("balls_per_over", 6) != 6 or info.get("overs") != (20 if mt == "T20" else 50):
                    continue
                people = info.get("registry", {}).get("people", {})
                pid = lambda n: people.get(n, n)
                for n, i in people.items():
                    names[i][n] += 1
                date = str(info["dates"][0])
                xi = {t: [pid(p) for p in ps] for t, ps in info.get("players", {}).items()}
                match_events = defaultdict(lambda: defaultdict(lambda: [0, 0, 0]))
                bowl = defaultdict(lambda: defaultdict(int))
                inn_rows = []
                for inn in d.get("innings", []):
                    if inn.get("super_over"):
                        continue
                    bat = inn["team"]
                    fld = next((t for t in info["teams"] if t != bat), None)
                    if fld is None or fld not in xi or bat not in xi:
                        continue
                    runs, balls = 0, 0
                    team_catches = 0
                    for over in inn.get("overs", []):
                        for dl in over["deliveries"]:
                            runs += dl["runs"]["total"]
                            ex = dl.get("extras", {})
                            if "wides" not in ex and "noballs" not in ex:
                                balls += 1
                                bowl[fld][pid(dl["bowler"])] += 1
                            for w in dl.get("wickets", []):
                                slot = {"caught": 0, "run out": 1, "stumped": 2}.get(w["kind"])
                                if slot is None:
                                    continue
                                if slot == 0:
                                    team_catches += 1
                                for f in w.get("fielders", []):
                                    if f.get("substitute") or "name" not in f:
                                        continue
                                    match_events[fld][pid(f["name"])][slot] += 1
                    if balls >= 60:
                        inn_rows.append({"date": date, "mt": mt, "venue": info.get("venue", ""), "fld": xi[fld], "bat": xi[bat], "bowl": dict(bowl[fld]), "runs": runs, "balls": balls, "tc": team_catches, "fteam": fld})
                for r in inn_rows:
                    tot = sum(r["bowl"].values()) or 1
                    r["bowl_share"] = {p: n / tot for p, n in r["bowl"].items()}
                innings += inn_rows
                for t, players in xi.items():
                    tc = sum(1 for r in inn_rows if r["fteam"] == t for _ in range(r["tc"]))
                    for p in players:
                        s = tallies[p]
                        s["m"] += 1; s["first"] = min(s["first"], date); s["last"] = max(s["last"], date); s["team_catches"] += tc
                        e = match_events[t].get(p)
                        if e:
                            s["c"] += e[0]; s["ro"] += e[1]; s["st"] += e[2]
                        s["bowl_balls"] += bowl[t].get(p, 0)
    return innings, tallies, names


def catch_table(tallies, k=30.0):
    keeper = {p for p, s in tallies.items() if s["st"] >= KEEPER_STUMPINGS}
    base = {}
    for role, grp in (("keeper", [s for p, s in tallies.items() if p in keeper]), ("fielder", [s for p, s in tallies.items() if p not in keeper])):
        m = sum(s["m"] for s in grp)
        base[role] = sum(s["c"] for s in grp) / max(1, m)
    out = {}
    for p, s in tallies.items():
        role = "keeper" if p in keeper else "fielder"
        shape, rate = base[role] * k, k
        post = gamma(a=s["c"] + shape, scale=1.0 / (s["m"] + rate))
        out[p] = {"role": role, "index": post.mean() / base[role], "lo": post.ppf(0.05) / base[role], "hi": post.ppf(0.95) / base[role], "per_match": s["c"] / max(1, s["m"]),
                  "share": s["c"] / s["team_catches"] if s["team_catches"] else float("nan"), "role_avg": base[role]}
    return out


def design(innings, ids, venues):
    """Sparse design: cohort intercepts | venue | batting XI | fielding XI | bowlers' share of overs. Target: runs per over, weight: overs."""
    col = {}
    def c(key):
        return col.setdefault(key, len(col))
    rows, cols, vals, y, w = [], [], [], [], []
    for i, r in enumerate(innings):
        feats = [(("coh", r["mt"]), 1.0), (("ven", r["venue"]), 1.0)] + [(("bat", p), 1.0) for p in r["bat"]] + [(("fld", p), 1.0) for p in r["fld"]] + [(("bwl", p), s) for p, s in r["bowl_share"].items()]
        for key, v in feats:
            rows.append(i); cols.append(c(key)); vals.append(v)
        y.append(r["runs"] / (r["balls"] / 6.0)); w.append(r["balls"] / 6.0)
    return sparse.csr_matrix((vals, (rows, cols)), shape=(len(innings), len(col))), np.array(y), np.array(w), col


def fit_effects(innings, alpha):
    X, y, w, col = design(innings, None, None)
    # intercept-like columns (cohort, venue) lightly regularised via the same ridge; player columns shrink strongly because alpha is shared
    m = Ridge(alpha=alpha, fit_intercept=True, solver="sparse_cg", tol=1e-6).fit(X, y, sample_weight=w)
    return m, col


def drop_group(innings, group):
    """Same design with the fielding-XI columns removed (to test whether they add anything)."""
    X, y, w, col = design(innings, None, None)
    keep = [j for key, j in col.items() if key[0] != group]
    return X[:, keep], y, w


def validate(innings):
    train = [r for r in innings if r["date"] < CUTOFF]; test = [r for r in innings if r["date"] >= CUTOFF]
    res = {"train_innings": len(train), "test_innings": len(test)}
    if len(test) < 200:
        return res
    X, y, w, col = design(train + test, None, None)
    n = len(train)
    best = None
    for alpha in (15, 100, 300, 1000, 3000):
        m = Ridge(alpha=alpha, solver="sparse_cg", tol=1e-6).fit(X[:n], y[:n], sample_weight=w[:n])
        mae = float(np.average(np.abs(m.predict(X[n:]) - y[n:]), weights=w[n:]))
        if best is None or mae < best[1]:
            best = (alpha, mae, m)
    alpha, mae_full, m = best
    keep = [j for key, j in col.items() if key[0] != "fld"]
    m2 = Ridge(alpha=alpha, solver="sparse_cg", tol=1e-6).fit(X[:n][:, keep], y[:n], sample_weight=w[:n])
    mae_nof = float(np.average(np.abs(m2.predict(X[n:][:, keep]) - y[n:]), weights=w[n:]))
    # does the fielding-XI sum predict what the no-fielding model gets wrong?
    resid = y[n:] - m2.predict(X[n:][:, keep])
    fcols = [j for key, j in col.items() if key[0] == "fld"]
    fsum = np.asarray(X[n:][:, fcols] @ m.coef_[fcols]).ravel()
    corr = float(np.corrcoef(fsum, resid)[0, 1])
    res.update({"alpha": alpha, "test_mae_rpo_with_fielding_xi": round(mae_full, 4), "test_mae_rpo_without_fielding_xi": round(mae_nof, 4), "gain": round(mae_nof - mae_full, 4), "corr_xi_effect_vs_unexplained": round(corr, 4)})
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    diag = {}
    for gender, label in (("male", "mens"), ("female", "womens")):
        innings, tallies, names = load(gender)
        diag[label] = {"innings": len(innings), "players": len(tallies), "validation": validate(innings)}
        print(label, diag[label], flush=True)
        alpha = diag[label]["validation"].get("alpha", 40)
        model, col = fit_effects(innings, alpha)
        resid = np.array([r["runs"] / (r["balls"] / 6.0) for r in innings]) - model.predict(design(innings, None, None)[0])
        sigma = float(np.sqrt(np.mean(resid ** 2)))
        n_inn = Counter(p for r in innings for p in r["fld"])
        ct = catch_table(tallies)
        rows = []
        for p, s in tallies.items():
            if s["m"] < MIN_MATCHES:
                continue
            eff = model.coef_[col[("fld", p)]] if ("fld", p) in col else 0.0
            name = names[p].most_common(1)[0][0] if names.get(p) else p
            c = ct[p]
            se = sigma / np.sqrt(max(1, n_inn[p])) * 20
            rows.append({"player_id": p, "player": name, "matches": s["m"], "first_match": s["first"], "last_match": s["last"], "likely_keeper": c["role"] == "keeper",
                         "catches": s["c"], "run_out_involvements": s["ro"], "stumpings": s["st"], "catches_per_match": round(c["per_match"], 3),
                         "catch_share_of_team_catches": round(c["share"], 3) if c["share"] == c["share"] else "", "catch_rate_index": round(c["index"], 3), "catch_rate_index_lo90": round(c["lo"], 3),
                         "catch_rate_index_hi90": round(c["hi"], 3), "overs_bowled_per_match": round(s["bowl_balls"] / 6.0 / s["m"], 2),
                         "runs_vs_avg_per_20_overs": round(-20.0 * eff, 2), "runs_vs_avg_se_approx": round(se, 2)})
        rows.sort(key=lambda r: -r["matches"])
        with open(OUT / f"{label}_fielders.csv", "w", newline="") as f:
            wr = csv.DictWriter(f, fieldnames=list(rows[0])); wr.writeheader(); wr.writerows(rows)
        diag[label]["rows"] = len(rows)
        diag[label]["sigma_rpo"] = round(sigma, 3)
    (OUT / "diagnostics.json").write_text(json.dumps(diag, indent=1))
    print(json.dumps(diag, indent=1))


if __name__ == "__main__":
    main()
