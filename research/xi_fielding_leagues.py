"""The XI fielding-index test, across every T20 league on Cricsheet plus T20 internationals.

Run: python -m research.xi_fielding_leagues --gender male --train-start 2016-01-01 --test-start 2025-01-01
Index: built from ALL men's (or women's) T20 matches pooled across competitions, oldest first, using only earlier dates (players are matched by Cricsheet
registry id, so a player's record follows him between leagues). Test: the production engine is replayed on each competition's eligible first innings;
one coefficient per target (runs, wickets) is fitted on the pooled training window, then scored on each competition's later matches. See research/xi_fielding_oot.py
for the method and limits. The Hundred (5-ball overs) and multi-day / non-20-over formats cannot be replayed by the engine, so they have descriptive statistics only."""
import argparse
import json
import statistics
import time
from pathlib import Path

from backtest_data import CACHE_DIR
from research.cricsheet_download import LEAGUE_ARCHIVES, LEAGUES
from research.xi_fielding_oot import OUT, K, baseline_rows, build_indices, read_archive
from collections import defaultdict
import random


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gender", choices=("male", "female"), default="male")
    ap.add_argument("--train-start", default="2016-01-01")
    ap.add_argument("--test-start", default="2025-01-01")
    ap.add_argument("--min-test-matches", type=int, default=25)
    a = ap.parse_args()
    fmt = "mens_t20" if a.gender == "male" else "womens_t20"
    t0 = time.time()
    archives = ["t20s_male_json.zip" if a.gender == "male" else "t20s_female_json.zip"] + [x for x in LEAGUE_ARCHIVES if (CACHE_DIR / x).exists()]
    pool, per_archive = {}, {}
    for name in archives:
        ms = read_archive(CACHE_DIR / name, "T20", a.gender)
        if ms:
            per_archive[name] = {m["match_id"] for m in ms}
            for m in ms:
                pool.setdefault(m["match_id"], m)
    matches = sorted(pool.values(), key=lambda m: (m["date"], m["match_id"]))
    index, coverage, hist = build_indices(matches)
    print(f"{fmt}: {len(matches)} pooled T20 matches from {len(per_archive)} archives, {hist['players']} players ({time.time() - t0:.0f}s)", flush=True)
    rows = []
    for name in per_archive:
        label = "T20 internationals" if name.startswith("t20s_") else LEAGUES[name.removesuffix("_json.zip")]
        got = baseline_rows(fmt, {i: pool[i] for i in per_archive[name]}, a.train_start, archive_path=CACHE_DIR / name)
        for r in got:
            r["league"] = label
            fi, bi = index[(r["match_id"], r["fielding_team"])]
            r["xf"], r["xb"], r["one"] = fi * r["rem"], bi * r["rem"], r["rem"]
            r["cov"] = coverage[(r["match_id"], r["fielding_team"])]
        rows += got
        print(f"  {label:<36}{len({r['match_id'] for r in got}):>5} replayable matches ({time.time() - t0:.0f}s)", flush=True)
    seen, uniq = set(), []
    for r in rows:  # a match could sit in two archives; keep one copy
        k = (r["match_id"], r["cp"])
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    rows = uniq
    train = [r for r in rows if r["date"] < a.test_start]
    test = [r for r in rows if r["date"] >= a.test_start]

    import numpy as np

    def ols(rs, pred, act, keys):  # no-intercept least squares of the residual on the chosen regressors (rem = remaining-overs share, acts as a bias term)
        X = np.array([[r[k] for k in keys] for r in rs]); y = np.array([r[act] - r[pred] for r in rs])
        return list(np.linalg.lstsq(X, y, rcond=None)[0])

    def score(rs, pred, act, keys, coefs):
        return statistics.fmean(abs(r[act] - r[pred] - sum(c * r[k] for c, k in zip(coefs, keys))) for r in rs)

    arms = {"bias only (control)": ("one",), "bias + bowling (control)": ("one", "xb"), "bias + bowling + fielding": ("one", "xb", "xf"), "fielding only": ("xf",)}
    targets = {"runs": ("pred_runs", "act_runs"), "wickets": ("pred_wk", "act_wk")}
    coefs = {(t, arm): ols(train, *targets[t], keys) for t in targets for arm, keys in arms.items()}
    out = {"gender": a.gender, "train_window": [a.train_start, a.test_start], "shrinkage_K": K, "train_matches": len({r["match_id"] for r in train}), "test_matches": len({r["match_id"] for r in test}),
           "coefficients": {f"{t} | {arm}": [round(c, 4) for c in v] for (t, arm), v in coefs.items()}, "groups": {}}

    def boot(rs, t, base_arm, cmp_arm, b=500, seed=7):
        """Paired bootstrap over matches of MAE(cmp_arm) - MAE(base_arm); base_arm None = the unadjusted production engine."""
        by = defaultdict(list)
        for r in rs:
            by[r["match_id"]].append(r)
        ids, rnd, ds = list(by), random.Random(seed), []
        pred, act = targets[t]
        f = lambda sample, arm: score(sample, pred, act, arms[arm] if arm else ("xf",), coefs[(t, arm)] if arm else [0.0])
        for _ in range(b):
            sample = [r for mid in (rnd.choice(ids) for _ in ids) for r in by[mid]]
            ds.append(f(sample, cmp_arm) - f(sample, base_arm))
        ds.sort()
        return round(f(rs, cmp_arm) - f(rs, base_arm), 4), [round(ds[int(.025 * b)], 4), round(ds[int(.975 * b)], 4)]

    def evaluate(rs):
        res = {"test_matches": len({r["match_id"] for r in rs}), "xi_players_with_10_prior_matches": round(statistics.fmean(r["cov"] for r in rs), 2)}
        for t, (pred, act) in targets.items():
            d = {"mae_production_engine": round(statistics.fmean(abs(r[act] - r[pred]) for r in rs), 3)}
            for arm in arms:
                d[f"delta vs engine: {arm}"] = boot(rs, t, None, arm)
            d["delta: fielding added to bias+bowling control"] = boot(rs, t, "bias + bowling (control)", "bias + bowling + fielding")
            res[t] = d
        return res
    out["groups"]["ALL competitions pooled"] = evaluate(test)
    for league in sorted({r["league"] for r in test}):
        g = [r for r in test if r["league"] == league]
        if len({r["match_id"] for r in g}) >= a.min_test_matches:
            out["groups"][league] = evaluate(g)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"leagues_{a.gender}.json").write_text(json.dumps(out, indent=2))
    print(json.dumps({k: v for k, v in out.items() if k != "groups"}, indent=1))
    for t in targets:
        print(f"\n{t.upper()}: MAE change vs the production engine (negative = better); last column = fielding added on top of the bowling control")
        print(f"{'group':<36}{'matches':>7}{'engine MAE':>11}{'bias':>8}{'+bowl':>8}{'+field':>8}   fielding added to bias+bowling [95% CI]")
        for k, v in out["groups"].items():
            x = v[t]; lo, hi = x["delta: fielding added to bias+bowling control"][1]
            print(f"{k:<36}{v['test_matches']:>7}{x['mae_production_engine']:>11}{x['delta vs engine: bias only (control)'][0]:>+8.3f}{x['delta vs engine: bias + bowling (control)'][0]:>+8.3f}{x['delta vs engine: bias + bowling + fielding'][0]:>+8.3f}   {x['delta: fielding added to bias+bowling control'][0]:>+.3f} [{lo:+.3f},{hi:+.3f}]")
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
