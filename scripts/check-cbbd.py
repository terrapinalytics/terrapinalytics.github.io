"""Check the CBBD feed alongside the ratings used by Basketball Live."""
import hashlib
import json
import os
from datetime import datetime, timezone
from math import isfinite
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

BASE_URL = "https://api.collegebasketballdata.com"
FACTORS = ("effectiveFieldGoalPct", "turnoverRatio", "offensiveReboundPct", "freeThrowRate")


def get_rows(endpoint, season, key):
    url = f"{BASE_URL}{endpoint}?{urlencode({'season': season})}"
    request = Request(url, headers={"Authorization": f"Bearer {key}", "Accept": "application/json"})
    try:
        with urlopen(request, timeout=45) as response:
            return json.load(response)
    except HTTPError as exc:
        hint = ""
        if exc.code in (401, 403):
            hint = " Check the repository's CBBD_API_KEY secret."
        raise SystemExit(f"{endpoint} returned HTTP {exc.code}.{hint}") from None


def index_season(rows, season):
    if not isinstance(rows, list) or len(rows) < 300:
        raise ValueError("Incomplete Division I response")
    indexed = {row["teamId"]: row for row in rows if row["season"] == season}
    if len(indexed) != len(rows):
        raise ValueError("Duplicate teams or mixed seasons in CBBD response")
    return indexed


def valid_number(value):
    return type(value) in (float, int) and isfinite(value)


def validate(rating_rows, stat_rows, season):
    ratings = index_season(rating_rows, season)
    stats = index_season(stat_rows, season)
    rating_values = {}
    for team_id, row in ratings.items():
        offense, defense, net = (row[field] for field in ("offensiveRating", "defensiveRating", "netRating"))
        ranks = [row["rankings"][field] for field in ("offense", "defense", "net")]
        if (not all(valid_number(value) for value in (offense, defense, net))
                or min(offense, defense) <= 0 or abs(offense - defense - net) > 0.25
                or not all(type(rank) is int and 1 <= rank <= len(ratings) for rank in ranks)):
            raise ValueError("Invalid adjusted efficiencies or national ranks in CBBD response")
        rating_values[team_id] = [offense, defense, net, *ranks]

    covered = {
        team_id for team_id in ratings.keys() & stats.keys()
        if valid_number(stats[team_id]["pace"]) and stats[team_id]["pace"] > 0
        and all(valid_number(stats[team_id][side]["fourFactors"][field])
                for side in ("teamStats", "opponentStats") for field in FACTORS)
    }
    maryland = next((team_id for team_id, row in ratings.items() if row["team"] == "Maryland"), None)
    if len(covered) < 0.95 * len(ratings) or maryland not in covered:
        raise ValueError("Insufficient overlap between CBBD ratings and team profiles")

    return ratings, stats, rating_values, covered, maryland


def summarize(rating_rows, stat_rows, season):
    ratings, stats, rating_values, covered, maryland = validate(rating_rows, stat_rows, season)
    fingerprint = hashlib.sha256(json.dumps(rating_values, sort_keys=True).encode()).hexdigest()
    offense, defense, net, _, _, rank = rating_values[maryland]
    return (
        f"- Coverage — {len(ratings)} rated teams, {len(covered)} with pace and both sets of Four Factors.\n"
        f"- Maryland — {stats[maryland]['games']} games in team stats, "
        f"AdjO {offense:.1f}, AdjD {defense:.1f}, AdjEM {net:+.1f}, national rank #{rank}.\n"
        f"- Team-game entries across matched profiles — {sum(stats[team]['games'] for team in covered)}.\n"
        f"- Ratings fingerprint — `{fingerprint}`. Compare across runs to detect changes.\n"
    )


def main():
    key = os.environ.get("CBBD_API_KEY")
    if not key:
        raise SystemExit("Add CBBD_API_KEY to GitHub Actions secrets, then rerun the check.")
    today = datetime.now(ZoneInfo("America/New_York")).date()
    season = today.year + (today.month >= 10)
    ratings = get_rows("/ratings/adjusted", season, key)
    stats = get_rows("/stats/team/season", season, key)
    summary = (
        f"## CBBD ratings check for {season - 1}–{str(season)[-2:]}\n\n"
        f"- Checked at {datetime.now(timezone.utc).isoformat(timespec='seconds')}. "
        "The current-ratings endpoint does not report a data-through date.\n"
        f"{summarize(ratings, stats, season)}\n"
        "Data provided by [CollegeBasketballData.com](https://collegebasketballdata.com/).\n"
    )
    print(summary)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        Path(path).write_text(summary)


if __name__ == "__main__":
    main()
