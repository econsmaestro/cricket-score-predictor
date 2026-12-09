# Per-fielder profiles (men's and women's T20 and ODI)

Files: `mens_fielders.csv` (2,228 players with at least 30 matches) and `womens_fielders.csv` (804 players). Built by `python -m research.fielder_profiles` from the Cricsheet snapshot in
`data/cricsheet/` (credit: [Cricsheet](https://cricsheet.org), ODC Attribution 1.0). Covers every T20 and ODI in the snapshot, internationals and leagues, 2001 to 2026.

## Read this first

Cricsheet records only successful dismissals and the fielders named on them. It does **not** record catching chances, dropped catches, misfields, saved runs or fielder positions. So:

* There is **no true catch efficiency** (catches taken divided by chances) in public data. `catch_rate_index` is a catching-rate proxy.
* There is **no direct "runs saved"** figure. `runs_vs_avg_per_20_overs` is a statistical estimate of how many more or fewer runs the fielding side conceded per 20 overs when the player was in its XI, compared to an average XI player. It cannot separate fielding from captaincy, wicketkeeping or unmeasured bowling. Treat it as a weak signal, not a rating of a person.

## Columns

| Column | Meaning |
|---|---|
| `player_id`, `player` | Cricsheet registry id and the most common name |
| `matches`, `first_match`, `last_match` | T20 and ODI matches in an XI, and the date range |
| `likely_keeper` | True if the player has 4 or more stumpings. Keepers catch far more, so they are benchmarked separately |
| `catches`, `run_out_involvements`, `stumpings` | Counts of dismissals naming him (substitute fielders excluded). A run-out names every fielder listed, so involvement is not an assist or a direct hit |
| `catches_per_match` | Catches divided by matches |
| `catch_share_of_team_catches` | His catches as a share of all catches taken by his side in his matches (what a team's catching volume gives each player) |
| `catch_rate_index` | Shrunk catches per match relative to the average player of the same role (1.00 = average, 1.50 = 50% above). Gamma-Poisson shrinkage with 30 pseudo-matches |
| `catch_rate_index_lo90`, `_hi90` | 90% credible interval for the index |
| `overs_bowled_per_match` | Bowling workload (bowlers have more catching chances behind them; a bowler's own caught-and-bowled is not counted) |
| `runs_vs_avg_per_20_overs` | Positive = the side conceded fewer runs per 20 overs with him in the XI than with an average player, after controlling for venue, the opposing batting XI and each bowler's share of overs (ridge regression, strongly shrunk) |
| `runs_vs_avg_se_approx` | Approximate standard error of that figure. It is usually larger than the figure itself, so most players are statistically indistinguishable from average |

## How well does it work? (chronological check, fit before 2024, tested on 2024 onwards)

| | Men | Women |
|---|---:|---:|
| Test innings | 7,542 | 3,524 |
| Error in runs per over with fielding-XI terms | 1.3241 | 1.1916 |
| Error without them | 1.3297 | 1.2139 |
| Correlation of the XI effect with what the rest of the model got wrong | 0.1015 | 0.1533 |

The fielding-XI terms improve out-of-sample prediction only marginally, and only after heavy shrinkage (ridge strength 1000); with lighter shrinkage they made predictions worse. A correlation of about 0.1 to 0.15 is a weak
signal. Individual figures have median standard errors of about 3 runs per 20 overs, bigger than the typical effect (spread about 2). **Do not rank or label individual players as good or poor fielders from `runs_vs_avg_per_20_overs`.**
Use it, if at all, in aggregate, and prefer the catching columns.

## Limits

* Catching rate depends on position (slip and wicketkeeper catch more), bowling style and team tactics, none of which are recorded.
* The roster is the Cricsheet XI; a player named in an XI who did not field (for example a concussion substitute) still counts as a match.
* Names are matched by Cricsheet registry id; a few players may be split or merged if the registry has errors.
* For real efficiency and runs saved you need event-level fielding data (chances, drops, misfields, saves), which is what the proposed data request is for.
