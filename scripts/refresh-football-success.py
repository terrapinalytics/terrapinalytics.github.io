"""Refresh the published football data from completed ESPN games."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import csv
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

import pyarrow.parquet as pq

from dashboard_sources import ESPN, RELEASE, fetch, json_from

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / 'scripts/build-football-success.py'
SITE = ROOT / 'assets/football-success'


def schedule_for(team, year, *, postseason=False):
    season_type = 3 if postseason else 2
    url = f'{ESPN}/football/college-football/teams/{team}/schedule?season={year}&seasontype={season_type}'
    doc = json_from(url)
    if str(doc['team']['id']) != str(team) or (not postseason and not doc['events']):
        raise ValueError(f'Missing ESPN schedule for team {team}, season {year}, type {season_type}')
    eastern = ZoneInfo('America/New_York')
    rows = []
    for event in doc['events']:
        competition = event['competitions'][0]
        if competition['status']['type']['name'] != 'STATUS_FINAL':
            continue
        sides = competition['competitors']
        scores = {int(side['team']['id']): int(side['score']['value']) for side in sides}
        if len(scores) != 2 or team not in scores:
            raise ValueError(f'Invalid final for team {team}: {event["id"]}')
        day = datetime.fromisoformat(competition['date']).astimezone(eastern).date()
        rows.append(dict(id=str(event['id']), team=str(team), date=str(day), season=year, opponent=str(next(t for t in scores if t != team)),
                         home=str(next(side['team']['id'] for side in sides if side['homeAway'] == 'home')),
                         neutral=competition.get('neutralSite', False), postseason=postseason,
                         week=event.get('week', {}).get('number', competition.get('week', {}).get('number', 0)),
                         scores=[scores[team], next(v for k, v in scores.items() if k != team)]))
    return rows


def schedules_for(pair):
    year, team = pair
    games = {row["id"]: row for row in schedule_for(team, year)}
    games.update((row["id"], row) for row in schedule_for(team, year, postseason=True))
    return list(games.values())


def archived_schedule(path, year, teams):
    rows = []
    with path.open() as stream:
        for g in csv.DictReader(stream):
            if g["status"] != "STATUS_FINAL":
                continue
            for side, opponent in (("home", "away"), ("away", "home")):
                if int(g[side+"_id"]) in teams:
                    rows.append(dict(id=g["game_id"], team=g[side+"_id"], home=g["home_id"],
                                     date=g["game_date"][:10], season=year, opponent=g[opponent+"_id"], neutral=g["neutral_site"]=="true",
                                     postseason=g["season_type"]=="3", week=int(g["week"] or 0),
                                     scores=[int(g[side+"_score"]), int(g[opponent+"_score"])]))
    return rows


def main():
    config = runpy.run_path(str(BUILDER))
    teams = list(config['TEAMS'])
    years = config['YEARS']
    before = json.loads((SITE / 'coverage.json').read_text())
    sharded = before.get('seasons') is not None
    previous = SITE if before.get('seasons') == list(years) and before.get('historyRevision') == config['HISTORY_REVISION'] else None
    changed_years = years[-1:] if previous else years

    with TemporaryDirectory() as temp:
        work = Path(temp)
        inputs = work / 'inputs'
        inputs.mkdir()
        output = work / 'output'
        schedule = work / 'schedule.json'
        sources = [(f'{year}.parquet', 'espn_cfb_pbp', year) for year in changed_years]
        sources += [(f'cfbd-{year}.parquet', 'cfbfastR_cfb_pbp', year)
                    for year in changed_years if year in config['FALLBACK_YEARS']]
        with ThreadPoolExecutor(max_workers=12) as pool:
            downloads = [pool.submit(fetch, f'{RELEASE}/{tag}/play_by_play_{year}.parquet',
                                     inputs / filename) for filename, tag, year in sources]
            downloads.extend(pool.submit(fetch, f'{RELEASE}/espn_cfb_team_box/team_box_{year}.parquet',
                                         inputs / f'box-{year}.parquet') for year in changed_years)
            downloads.extend(pool.submit(fetch, f'{RELEASE}/{config["NCAA_TAG"]}/{config["NCAA_TAG"]}_{year}.parquet',
                                         inputs / f'ncaa-{year}.parquet')
                             for year in changed_years if year in config['NCAA_YEARS'])
            downloads.extend(pool.submit(fetch, f'{RELEASE}/espn_cfb_schedules/cfb_schedule_{year}.csv',
                                         inputs / f'schedule-{year}.csv') for year in changed_years)
            finals = [row for team_rows in pool.map(schedules_for,
                      ((year, team) for year in changed_years if year >= 2014 for team in teams)) for row in team_rows]
            for download in downloads:
                download.result()
        for year in changed_years:
            if year < 2014:
                finals.extend(archived_schedule(inputs / f'schedule-{year}.csv', year, teams))
        if len({(r['id'], r['team']) for r in finals}) != len(finals):
            raise ValueError('Duplicate ESPN schedule rows')
        title = config["TITLE_2026"]
        if any(int(g["id"]) == title for g in finals):
            primary = inputs / "2026.parquet"
            if pq.read_table(primary, columns=["game_id"], filters=[("game_id", "=", title)]).num_rows == 0:
                with ThreadPoolExecutor(max_workers=2) as pool:
                    fallback = pool.submit(fetch, f"{RELEASE}/cfbfastR_cfb_pbp/play_by_play_2026.parquet",
                                           inputs / "cfbd-2026.parquet")
                    summary = pool.submit(fetch, config["TITLE_2026_SUMMARY"], inputs / f"title-{title}.json")
                    fallback.result()
                    summary.result()
        schedule.write_text(json.dumps(finals))
        command = [sys.executable, str(BUILDER), str(inputs), '--schedule', str(schedule), '--output', str(output)]
        if previous:
            command.extend(['--previous', str(previous)])
        subprocess.run(command, check=True)

        after = json.loads((output / 'coverage.json').read_text())
        for season in after['bySeason']:
            if season['season'] not in changed_years:
                continue
            rows = [row for row in finals if row['season'] == season['season']]
            canonical = json.dumps(sorted(rows, key=lambda row: (row['id'], row['team'])), sort_keys=True).encode()
            season['scheduleValidation'] = {
                'source': (f'{ESPN}/football/college-football/teams/{{team}}/schedule'
                           if season['season'] >= 2014 else f'{RELEASE}/espn_cfb_schedules/cfb_schedule_{season["season"]}.csv'),
                'seasonTypes': [2, 3], 'completedTeamGames': len(rows),
                'sha256': hashlib.sha256(canonical).hexdigest(),
            }
        if after['asOf'] < before['asOf']:
            raise ValueError('Football coverage date regressed')
        for year in changed_years:
            for team in teams:
                relative = Path('seasons') / str(year) / 'teams' / f'{team}.json'
                old_path = SITE / relative if sharded else SITE / 'teams' / relative.name
                old_games = {r[0] for r in json.loads(old_path.read_text())['games'] if r[1] == year} if old_path.exists() else set()
                rows = json.loads((output / relative).read_text())['games']
                new_games = {r[0] for r in rows}
                if not (old_games - config["PARTIAL_GAMES"]) <= new_games or len(new_games) != len(rows):
                    raise ValueError(f'Lost or duplicate football games for {team} in {year}')

        changed = any(not (SITE / path.relative_to(output)).exists() or
                      (SITE / path.relative_to(output)).read_bytes() != path.read_bytes()
                      for path in output.rglob('*') if path.is_file() and path.suffix != '.zip'
                      and path.name != 'coverage.json')
        def without_timestamp(index):
            return {key: value for key, value in index.items() if key != 'retrievedAt'}

        changed = changed or without_timestamp(before) != without_timestamp(after)
        if changed:
            after['retrievedAt'] = datetime.now(ZoneInfo('UTC')).isoformat(timespec='seconds')
            (output / 'coverage.json').write_text(json.dumps(after, separators=(',', ':')) + '\n')
            shutil.copytree(output, SITE, dirs_exist_ok=True)
            if not previous:
                shutil.rmtree(SITE / 'teams', ignore_errors=True)
                for filename in ('penalties.json', 'benchmark-teams.json.gz'):
                    (SITE / filename).unlink(missing_ok=True)
            print(f'Football data updated through {after["asOf"]}.')
        else:
            print('Football data is unchanged.')


if __name__ == '__main__':
    main()
