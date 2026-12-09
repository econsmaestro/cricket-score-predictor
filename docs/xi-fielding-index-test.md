# Public-data fielding index: league statistics and a chronological test

Run on 2026-12-09 from the free Cricsheet archives (ODC Attribution 1.0; credit Cricsheet when publishing derived results). Code: `research/cricsheet_download.py`,
`research/league_stats.py`, `research/xi_fielding_oot.py`, `research/xi_fielding_leagues.py`. Raw archives live in `backtest_cache/` (git-ignored).

## 1. What fielding information Cricsheet records, by competition

Only successful dismissals name fielders. Nothing records chances, drops, misfields, runs saved, catch difficulty or fielder position. The share of wickets that
name a fielder ranges from about 47% to 74%, and the share of run-outs that name two or more fielders swings from 0% to 79% between competitions: it reflects each
scorer's convention, so "two fielders named" must not be read as "relay throw" or "one name" as "direct hit" across competitions.

| Competition | Matches | First | Last | Wickets | Fielder named | Run-outs naming 2+ fielders | Substitute fielders |
|---|---:|---|---|---:|---:|---:|---:|
| T20 internationals | 5,916 | 2005-02-17 | 2026-12-08 | 74,441 | 62.9% | 50% | 1.3% |
| T20I (men's) | 3,665 | 2005-02-17 | 2026-12-08 | 47,152 | 66.5% | 51% | 1.5% |
| One-day internationals | 3,257 | 2002-06-27 | 2026-12-07 | 47,300 | 64.6% | 42% | 2.2% |
| ODI (men's) | 2,637 | 2002-06-27 | 2026-12-07 | 38,353 | 65.6% | 42% | 2.3% |
| Multi-day matches | 2,257 | 2006-12-05 | 2026-12-03 | 68,279 | 60.3% | 17% | 1.2% |
| One-day matches (domestic) | 2,097 | 2010-05-28 | 2026-11-16 | 31,358 | 63.8% | 23% | 1.1% |
| T20 Blast | 1,570 | 2014-05-16 | 2026-07-18 | 19,889 | 69.7% | 4% | 0.6% |
| County Championship | 1,483 | 2014-04-06 | 2026-09-24 | 44,602 | 57.9% | 7% | 0.9% |
| Indian Premier League | 1,243 | 2008-04-18 | 2026-05-31 | 14,705 | 72.9% | 45% | 2.1% |
| Test matches | 930 | 2001-12-19 | 2026-11-27 | 29,891 | 62.5% | 35% | 1.9% |
| One-Day Cup | 887 | 2014-07-26 | 2026-09-20 | 12,942 | 67.2% | 7% | 0.9% |
| Syed Mushtaq Ali Trophy | 828 | 2016-01-02 | 2026-12-06 | 10,136 | 72.9% | 8% | 2.2% |
| Big Bash League | 662 | 2011-12-16 | 2026-01-25 | 8,203 | 72.6% | 36% | 1.6% |
| Women's Big Bash League | 562 | 2015-12-18 | 2026-12-05 | 6,678 | 63.7% | 29% | 0.3% |
| Bangladesh Premier League | 469 | 2012-02-11 | 2026-01-23 | 5,944 | 70.8% | 38% | 2.5% |
| Super Smash | 467 | 2013-01-20 | 2026-01-31 | 5,849 | 71.3% | 39% | 0.7% |
| Caribbean Premier League | 445 | 2013-07-30 | 2026-09-20 | 5,497 | 66.9% | 22% | 2.2% |
| The Hundred | 389 | 2021-07-21 | 2026-08-16 | 4,569 | 71.4% | 61% | 0.7% |
| Pakistan Super League | 357 | 2016-02-04 | 2026-05-03 | 4,506 | 67.5% | 33% | 2.7% |
| Plunket Shield | 349 | 2012-10-27 | 2026-11-28 | 10,828 | 65.7% | 53% | 1.5% |
| Non-official T20 internationals | 320 | 2010-06-04 | 2024-05-26 | 4,034 | 56.5% | 12% | 0.8% |
| CSA T20 Challenge | 314 | 2012-02-15 | 2024-10-27 | 3,645 | 68.9% | 44% | 2.0% |
| Sheffield Shield | 227 | 2017-03-26 | 2026-12-03 | 7,235 | 67.4% | 3% | 0.7% |
| Rachael Heyhoe Flint Trophy | 189 | 2020-08-29 | 2024-09-21 | 2,901 | 56.3% | 2% | 0.3% |
| Major Clubs Limited Over Tournament | 160 | 2024-06-10 | 2026-09-11 | 2,438 | 61.7% | 45% | 2.2% |
| International League T20 | 157 | 2023-01-13 | 2026-12-08 | 1,955 | 71.6% | 55% | 1.5% |
| Lanka Premier League | 143 | 2020-11-26 | 2026-08-08 | 1,869 | 70.9% | 57% | 3.0% |
| Major League Tournament | 134 | 2024-12-27 | 2026-03-28 | 3,697 | 59.4% | 37% | 4.3% |
| SA20 | 130 | 2023-01-10 | 2026-01-25 | 1,596 | 70.9% | 62% | 2.7% |
| ECB Women's One-Day Cup | 130 | 2025-04-23 | 2026-09-19 | 1,937 | 60.1% | 73% | 1.0% |
| One-Day Cup (Australia) | 127 | 2021-02-15 | 2026-11-16 | 1,953 | 74.3% | 11% | 1.1% |
| Charlotte Edwards Cup | 124 | 2021-06-26 | 2024-06-22 | 1,602 | 64.0% | 1% | 0.4% |
| Major Clubs T20 Tournament | 121 | 2024-05-12 | 2026-09-16 | 1,583 | 68.9% | 50% | 1.2% |
| Women's T20 Blast | 112 | 2025-05-30 | 2026-07-17 | 1,410 | 66.7% | 37% | 0.2% |
| Inter-Provincial Twenty20 Trophy | 111 | 2016-05-27 | 2026-07-29 | 1,436 | 70.5% | 39% | 0.6% |
| Major League Cricket | 109 | 2023-07-13 | 2026-07-18 | 1,406 | 71.9% | 47% | 2.2% |
| Women's Cricket Super League | 95 | 2016-07-30 | 2019-09-01 | 1,163 | 68.0% | 0% | 0.4% |
| Nepal Premier League | 94 | 2024-11-30 | 2026-11-21 | 1,294 | 66.5% | 60% | 2.4% |
| Inter-Provincial Limited Over Cup | 90 | 2016-05-02 | 2026-07-23 | 1,332 | 65.4% | 40% | 0.8% |
| Women's Premier League | 88 | 2023-03-04 | 2026-02-05 | 1,079 | 67.9% | 79% | 0.7% |
| Mzansi Super League | 56 | 2018-11-16 | 2019-12-16 | 665 | 67.1% | 65% | 1.6% |
| Bob Willis Trophy | 47 | 2020-08-01 | 2021-09-28 | 1,381 | 59.5% | 0% | 1.3% |
| FairBreak Invitational Tournament | 39 | 2022-05-04 | 2023-04-16 | 436 | 72.7% | 57% | 0.3% |
| Women's Caribbean Premier League | 33 | 2022-08-31 | 2026-09-17 | 425 | 64.0% | 71% | 0.7% |
| European T20 Premier League | 31 | 2026-08-26 | 2026-09-20 | 381 | 70.9% | 41% | 1.1% |
| T20 Blaze | 17 | 2019-03-29 | 2022-06-14 | 209 | 50.7% | 0% | 0.0% |
| Women's T20 Challenge | 13 | 2018-05-22 | 2022-05-28 | 161 | 69.6% | 67% | 0.9% |
| Super 50 | 8 | 2022-06-17 | 2022-06-25 | 103 | 46.6% | 10% | 2.1% |
| CSA Pro20 | 6 | 2026-09-25 | 2026-09-29 | 59 | 61.0% | 25% | 0.0% |

## 2. The test

*Index.* For each XI, the sum over its players of (shrunk per-match rate of catches + run-out involvements + stumpings) minus the league rate, built from **earlier dates only**
(players matched by Cricsheet registry id across competitions, K = 30 pseudo-matches of shrinkage). *Controls.* A bowling-strength index (wickets credited to the bowler) because
strong attacks create catches, and a bias term because the engine's predictions are systematically off. *Evaluation.* The current production engine is replayed on every eligible
first innings (T20 internationals and each T20 league). Coefficients are fitted on 2016-01-01 to 2024-12-31 and scored on matches from 2025-01-01; the CI is a paired bootstrap over matches.
Cells show the change in mean absolute error against the engine (negative is better).

### Men's T20, runs (all competitions pooled and by competition)
| Group | Test matches | Engine MAE | + bias | + bias + bowling | + bias + bowling + fielding | Fielding added (95% CI) |
|---|---:|---:|---:|---:|---:|---:|
| ALL competitions pooled | 2179 | 23.442 | -0.608 | -0.609 | -0.611 | -0.002 [-0.008, +0.004] |
| Bangladesh Premier League | 74 | 25.573 | -0.920 | -0.954 | -0.952 | +0.002 [-0.028, +0.033] |
| Big Bash League | 63 | 24.194 | -1.168 | -1.142 | -1.191 | -0.048 [-0.088, -0.009] |
| Caribbean Premier League | 64 | 26.712 | -1.713 | -1.651 | -1.628 | +0.023 [-0.013, +0.054] |
| European T20 Premier League | 26 | 20.408 | -0.564 | -0.558 | -0.548 | +0.010 [-0.047, +0.071] |
| Indian Premier League | 138 | 25.242 | -0.098 | -0.096 | -0.092 | +0.004 [-0.018, +0.028] |
| International League T20 | 91 | 24.569 | -1.463 | -1.397 | -1.402 | -0.005 [-0.025, +0.015] |
| Major Clubs T20 Tournament | 66 | 21.755 | -0.720 | -0.710 | -0.712 | -0.002 [-0.030, +0.028] |
| Major League Cricket | 63 | 28.597 | -0.643 | -0.674 | -0.697 | -0.022 [-0.079, +0.031] |
| Nepal Premier League | 61 | 22.452 | -1.817 | -1.850 | -1.882 | -0.032 [-0.066, +0.001] |
| Pakistan Super League | 72 | 22.642 | -0.127 | -0.131 | -0.143 | -0.012 [-0.054, +0.032] |
| SA20 | 57 | 26.404 | -1.150 | -1.166 | -1.206 | -0.040 [-0.084, +0.011] |
| Super Smash | 47 | 23.179 | +0.246 | +0.256 | +0.287 | +0.031 [-0.004, +0.065] |
| Syed Mushtaq Ali Trophy | 127 | 23.75 | -1.099 | -1.121 | -1.104 | +0.017 [-0.002, +0.037] |
| T20 Blast | 235 | 24.689 | -0.374 | -0.384 | -0.371 | +0.013 [-0.002, +0.030] |
| T20 internationals | 943 | 21.968 | -0.399 | -0.401 | -0.405 | -0.004 [-0.013, +0.004] |

### Men's T20, wickets
| Group | Test matches | Engine MAE | + bias | + bias + bowling | + bias + bowling + fielding | Fielding added (95% CI) |
|---|---:|---:|---:|---:|---:|---:|
| ALL competitions pooled | 2179 | 1.943 | -0.447 | -0.446 | -0.447 | -0.001 [-0.001, -0.000] |
| Bangladesh Premier League | 74 | 1.941 | -0.360 | -0.352 | -0.353 | -0.001 [-0.003, +0.001] |
| Big Bash League | 63 | 2.013 | -0.566 | -0.568 | -0.570 | -0.002 [-0.004, +0.001] |
| Caribbean Premier League | 64 | 1.666 | -0.246 | -0.247 | -0.248 | -0.000 [-0.003, +0.002] |
| European T20 Premier League | 26 | 2.146 | -0.470 | -0.466 | -0.468 | -0.002 [-0.007, +0.002] |
| Indian Premier League | 138 | 1.662 | -0.281 | -0.272 | -0.274 | -0.002 [-0.003, -0.001] |
| International League T20 | 91 | 1.714 | -0.279 | -0.277 | -0.278 | -0.000 [-0.002, +0.001] |
| Major Clubs T20 Tournament | 66 | 2.033 | -0.553 | -0.547 | -0.547 | -0.001 [-0.003, +0.001] |
| Major League Cricket | 63 | 1.981 | -0.407 | -0.403 | -0.403 | -0.000 [-0.004, +0.003] |
| Nepal Premier League | 61 | 1.751 | -0.319 | -0.315 | -0.315 | -0.000 [-0.002, +0.002] |
| Pakistan Super League | 72 | 1.967 | -0.572 | -0.567 | -0.568 | -0.001 [-0.004, +0.003] |
| SA20 | 57 | 1.425 | -0.004 | -0.003 | +0.000 | +0.003 [+0.001, +0.006] |
| Super Smash | 47 | 1.753 | -0.425 | -0.423 | -0.424 | -0.001 [-0.004, +0.001] |
| Syed Mushtaq Ali Trophy | 127 | 2.279 | -0.653 | -0.648 | -0.646 | +0.002 [+0.000, +0.003] |
| T20 Blast | 235 | 2.066 | -0.522 | -0.524 | -0.525 | -0.001 [-0.002, +0.000] |
| T20 internationals | 943 | 1.998 | -0.479 | -0.481 | -0.481 | -0.001 [-0.001, +0.000] |

### Women's T20, runs
| Group | Test matches | Engine MAE | + bias | + bias + bowling | + bias + bowling + fielding | Fielding added (95% CI) |
|---|---:|---:|---:|---:|---:|---:|
| ALL competitions pooled | 1041 | 17.24 | +0.006 | +0.001 | +0.087 | +0.086 [+0.013, +0.159] |
| Super Smash | 49 | 15.192 | +0.035 | +0.467 | +0.204 | -0.264 [-0.680, +0.181] |
| T20 internationals | 765 | 16.267 | -0.001 | -0.025 | +0.141 | +0.166 [+0.082, +0.256] |
| Women's Big Bash League | 69 | 20.516 | +0.037 | -0.161 | -0.312 | -0.151 [-0.436, +0.101] |
| Women's Premier League | 44 | 23.682 | +0.029 | -0.044 | -0.229 | -0.185 [-0.548, +0.197] |
| Women's T20 Blast | 102 | 20.541 | +0.016 | +0.064 | +0.031 | -0.033 [-0.265, +0.179] |

### Women's T20, wickets
| Group | Test matches | Engine MAE | + bias | + bias + bowling | + bias + bowling + fielding | Fielding added (95% CI) |
|---|---:|---:|---:|---:|---:|---:|
| ALL competitions pooled | 1041 | 1.656 | -0.170 | -0.166 | -0.172 | -0.005 [-0.009, -0.003] |
| Super Smash | 49 | 1.722 | -0.269 | -0.260 | -0.259 | +0.001 [-0.015, +0.017] |
| T20 internationals | 765 | 1.625 | -0.134 | -0.135 | -0.139 | -0.005 [-0.009, -0.002] |
| Women's Big Bash League | 69 | 1.617 | -0.135 | -0.118 | -0.119 | -0.001 [-0.011, +0.010] |
| Women's Premier League | 44 | 1.918 | -0.286 | -0.254 | -0.267 | -0.014 [-0.031, +0.003] |
| Women's T20 Blast | 102 | 1.745 | -0.339 | -0.322 | -0.335 | -0.013 [-0.022, -0.005] |

## 3. Reading it

1. Without the controls the index looks helpful: pooled men's T20 runs MAE falls by about 0.12 and wickets MAE by about 0.08, with intervals that exclude zero.
2. That gain is not fielding. A constant shift that scales with overs remaining (the "bias" column) is worth about 0.61 runs and 0.45 wickets MAE on its own, and once it is included
   the fielding index adds nothing measurable: -0.002 runs [-0.008, +0.004] and -0.001 wickets in men's T20; in women's T20 it is slightly worse on runs (+0.086) and negligible on wickets.
   The index had been soaking up the engine's bias.
3. A bowling-strength control does not change that conclusion.
4. So: the public data's catches, run-outs and stumpings do not predict runs or wickets beyond the engine's own bias. That is consistent with the limit already stated: dismissals-only data cannot separate
   fielding from bowling, opposition and luck, and has no denominator of chances.
5. Side finding, not a fielding result: a simple pre-2025 bias correction improves 2025-26 men's T20 replay by about 0.6 runs and 0.45 wickets MAE (wickets from about 1.94 to about 1.50). That matches
   the wicket under-prediction noted in `docs/wicket-calibration-phase2.md`; it is a calibration task for the main engine, not evidence about fielding.

## 4. Limits

* The production engine's player and venue priors are not timestamp-frozen, so the baseline is not a clean out-of-time model; only the add-on coefficients are fitted chronologically.
* Competitions are replayed with the engine's neutral fielding rating for unlisted teams, so the engine's hand-assigned rating mainly affects international fixtures.
* The Hundred (5-ball overs), Tests, multi-day and one-day domestic formats cannot be replayed by the engine; they have descriptive statistics only. ODI pooled testing is not run here.
* The index counts dismissals taken, not opportunities, and mixes in wicketkeeping role and batting styles. A zero result here does not show that fielding does not matter; it shows this public proxy cannot detect it.
* Many per-competition cells are small (25 to 235 test matches); read the pooled rows first.

## 5. Reproduce

```sh
python -m research.cricsheet_download --leagues --types    # about 220 MB into backtest_cache/
python -m research.league_stats
python -m research.xi_fielding_leagues --gender male
python -m research.xi_fielding_leagues --gender female
```
