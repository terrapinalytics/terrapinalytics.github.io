"""Refresh the validated Bart Torvik ratings used by Basketball Live."""
import csv
import json
from datetime import datetime
from math import isfinite
from pathlib import Path
from zoneinfo import ZoneInfo

from dashboard_sources import fetch

SCRIPTS = Path(__file__).resolve().parent
SNAPSHOT = SCRIPTS / 'torvik-ratings.json'


def parse_ratings(raw, team_ids):
    rows = list(csv.DictReader(raw.decode('utf-8-sig').splitlines()))
    if len(rows) < 300 or len({row['team'] for row in rows}) != len(rows):
        raise ValueError('Incomplete Torvik Division I table')
    metrics = []
    for row in rows:
        offense = float(row['adjoe'])
        defense = float(row['adjde'])
        if not all(isfinite(value) and value > 0 for value in (offense, defense)):
            raise ValueError(f'Invalid adjusted efficiency for {row["team"]}')
        ranks = [int(row[key]) for key in ('oe Rank', 'de Rank', 'rank')]
        if not all(1 <= rank <= len(rows) for rank in ranks):
            raise ValueError(f'Invalid national rank for {row["team"]}')
        metrics.append((team_ids.get(row['team']), offense, defense, *ranks))
    margins = sorted((o - d for _, o, d, *_ in metrics), reverse=True)
    adjusted = {
        team: [[o, orank], [d, drank], [o - d, 1 + margins.index(o - d)], rank]
        for team, o, d, orank, drank, rank in metrics if team
    }
    if len(adjusted) < .95 * len(rows) or '120' not in adjusted:
        raise ValueError('Incomplete Torvik to ESPN team mapping')
    return adjusted, len(rows)


def main():
    today = datetime.now(ZoneInfo('America/New_York')).date()
    season = today.year + (today.month >= 10)
    team_ids = json.loads((SCRIPTS / 'torvik-team-ids.json').read_text())
    raw = fetch(f'https://barttorvik.com/{season}_team_results.csv')
    adjusted, count = parse_ratings(raw, team_ids)
    payload = dict(season=season, ratingsDate=today.isoformat(), ratingsCount=count, adjusted=adjusted)
    pending = SNAPSHOT.with_suffix('.tmp')
    pending.write_text(json.dumps(payload, separators=(',', ':'), sort_keys=True, allow_nan=False) + '\n')
    pending.replace(SNAPSHOT)
    print(f'Validated {len(adjusted)} of {count} Torvik teams for {season} on {today}.')


if __name__ == '__main__':
    main()
