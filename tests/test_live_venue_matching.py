"""Live-match venue matching: unlisted grounds must not be swapped for
unrelated grounds that only share generic words like "International
Cricket Stadium" (user report: New Chandigarh loaded as Nassau County, NY)."""
import pytest

from prediction import ALL_VENUES
from routes import ADDITIONAL_VENUE_COUNTRIES, live_venue_timezone, match_live_venue

MULLANPUR = "Maharaja Yadavindra Singh International Cricket Stadium, Mullanpur"


@pytest.mark.parametrize("scraped", [
    "Maharaja Yadavindra Singh International Cricket Stadium, Mullanpur",
    "Maharaja Yadavindra Singh International Cricket Stadium, New Chandigarh",
    "Maharaja Yadavindra Singh International Cricket Stadium, Mullanpur, Chandigarh",
    "Maharaja Yadavindra Singh Stadium",
])
def test_mullanpur_ground_resolves_to_itself(scraped):
    assert MULLANPUR in ADDITIONAL_VENUE_COUNTRIES
    assert match_live_venue(scraped) == MULLANPUR


def test_mullanpur_uses_india_timezone():
    assert live_venue_timezone(MULLANPUR) == "Asia/Kolkata"


@pytest.mark.parametrize("scraped", [
    "Some Unlisted International Cricket Stadium, New Town",
    "Example International Cricket Stadium, Nowhereville",
    "Random Cricket Ground",
])
def test_generic_words_alone_do_not_produce_a_match(scraped):
    assert match_live_venue(scraped) is None


def test_unlisted_new_ground_is_not_matched_to_nassau_county():
    result = match_live_venue("Riverside International Cricket Stadium, New Chandigarh")
    assert result is None or "Nassau" not in result


def test_every_known_venue_still_matches_itself():
    for venue in ALL_VENUES:
        assert match_live_venue(venue) == venue


def test_empty_venue_returns_none():
    assert match_live_venue("") is None
    assert match_live_venue(None) is None
