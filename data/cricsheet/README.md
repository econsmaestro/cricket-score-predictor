# Cricsheet ball-by-ball data (all matches, split by gender)

* `mens/<year>_male_json.zip`: every men's match played in that year (18,762 matches in total).
* `womens/<year>_female_json.zip`: every women's match played in that year (4,800 matches in total).
* `MANIFEST.json`: match count, size and SHA-256 for every archive, and the download time.

Each zip contains one JSON file per match (`<match_id>.json`) in [Cricsheet's JSON format](https://cricsheet.org/format/json/): deliveries, runs, extras, dismissals and
the fielders named on them, players, venue, toss and outcome. Every level of cricket Cricsheet covers is included (internationals, franchise leagues, domestic one-day and
multi-day cricket).

## Source and licence

Data from [Cricsheet](https://cricsheet.org), downloaded from https://cricsheet.org/downloads/ (see `MANIFEST.json` for the date). Licensed under the
[Open Data Commons Attribution License 1.0](https://opendatacommons.org/licenses/by/1-0/) (ODC-By): you may use, adapt and redistribute it, provided you credit Cricsheet and keep this notice.
Cricsheet withholds a few matches at the request of the boards concerned, so the archives are not guaranteed to be exhaustive.

## Refresh

```sh
python -m research.cricsheet_snapshot --force
```

## Read it

```python
import json, zipfile
with zipfile.ZipFile("data/cricsheet/mens/2026_male_json.zip") as zf:
    match = json.loads(zf.read(zf.namelist()[0]))
print(match["info"]["teams"], match["info"]["dates"])
```
