"""Build and validate the current season using the original officiating model."""
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import date, datetime, time, timedelta
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

from dashboard_sources import ESPN, RELEASE, fetch, json_from
from officiating.pack_games import IncompleteBoxScore, audited, boxscore_summary
from officiating.reconcile import reconcile

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / 'assets/fouls'
SEASON = 2027
ESPN_MBB = f'{ESPN}/basketball/mens-college-basketball'
SOURCES = {
    'box': ('espn_mens_college_basketball_team_boxscores', 'team_box_{year}.csv'),
    'sched': ('espn_mens_college_basketball_schedules', 'mbb_schedule_{year}.csv'),
    'off': ('espn_mens_college_basketball_officials', 'officials_{year}.csv'),
    'ncaa_csv': ('ncaa_mbb_pbp', 'ncaa_mbb_pbp_{year}.csv.gz'),
    'poss': ('ncaa_mbb_possessions', 'ncaa_mbb_possessions_{year}.csv.gz'),
}
# Big Ten box-score totals for missing ESPN lines on November 27, 2026.
# Fields are team ID, field-goal attempts, free-throw attempts, ORB, TO, and PF.
BOX_FALLBACK = {
    '401920737': [('111', 54, 14, 12, 16, 17), ('77', 61, 14, 11, 13, 13)],
    '401929289': [('213', 54, 21, 12, 14, 20), ('344', 61, 27, 13, 5, 19)],
}

# Missouri State's official box score supplies team totals and crew for this ESPN final.
# https://missouristatebears.com/sports/mens-basketball/stats/2026/lindenwood/boxscore/8045
SUMMARY_FALLBACK = {
    '401928625': (
        {'2623': (12, 67 - 16 + 9 + .475 * 24), '2815': (18, 64 - 13 + 13 + .475 * 16)},
        ['Bharat Ramnanan', 'Kevin Mathis', 'Mike Wallace'],
    ),
}


def fill_known_box_gaps(path):
    with path.open(newline='') as file:
        reader = csv.DictReader(file)
        fields = reader.fieldnames
        present = {(r['game_id'], r['team_id']) for r in reader
                   if r['game_id'] in BOX_FALLBACK and r['fouls']}
    with path.open('a', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        for gid, rows in BOX_FALLBACK.items():
            for tid, fga, fta, oreb, turnovers, fouls in rows:
                if (gid, tid) not in present:
                    writer.writerow(dict(game_id=gid, team_id=tid, season_type='2',
                                         game_date='2026-11-27', field_goals_attempted=fga,
                                         free_throws_attempted=fta, offensive_rebounds=oreb,
                                         total_turnovers=turnovers, fouls=fouls))


def read_gzip(path):
    with gzip.open(path, 'rt') as file:
        return json.load(file)


def write_gzip(path, data):
    raw = json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode()
    path.write_bytes(gzip.compress(raw, mtime=0))


def source_url(tag, name):
    return f'{RELEASE}/{tag}/{name.format(year=SEASON)}'


def finals_on(day):
    return json_from(f'{ESPN_MBB}/scoreboard?dates={day:%Y%m%d}&groups=50&limit=300')['events']


def summarize(event, conferences, names):
    summary = json_from(f'{ESPN_MBB}/summary?event={event["id"]}')
    try:
        return boxscore_summary(event, summary, conferences, names)
    except IncompleteBoxScore as error:
        if event['id'] in SUMMARY_FALLBACK:
            stats, refs = SUMMARY_FALLBACK[event['id']]
            return boxscore_summary(event, summary, conferences, names,
                                    fallback_stats=stats, fallback_refs=refs)
        print(f'Deferring game {event["id"]}: {error}')
        return None


def refresh(work, today):
    first = (today - timedelta(days=7)).isoformat()
    originals = read_gzip(SITE / f'games-{SEASON}.json.gz')
    original = {game['id']: game for game in originals}
    if len(original) != len(originals):
        raise ValueError('Published game IDs are duplicated')
    games = original.copy()
    work.joinpath('data').mkdir()
    schedule_days = [today - timedelta(days=n) for n in range(7, -1, -1)]
    coverage_path = SITE / f'coverage-{SEASON}.json'
    previous_coverage = json.loads(coverage_path.read_text()) if coverage_path.exists() else {}
    expected = previous_coverage.get('finals', {})
    with ThreadPoolExecutor(max_workers=8) as pool:
        downloads = [pool.submit(fetch, source_url(tag, name), work / 'data' / file)
                     for file, (tag, name) in SOURCES.items()]
        boards = list(pool.map(finals_on, schedule_days))
        for download in downloads:
            download.result()
    sources = {file: {'url': source_url(tag, name),
                      'sha256': hashlib.sha256((work / 'data' / file).read_bytes()).hexdigest()}
               for file, (tag, name) in SOURCES.items()}
    fill_known_box_gaps(work / 'data/box')
    for script in ('expand_data.py', 'build_players.py'):
        subprocess.run([sys.executable, str(ROOT / 'scripts/officiating' / script),
                        str(SEASON)], cwd=work, check=True)
    source_games = audited(work, SEASON)
    teams = {game[side]: (game[side+'c'], game[side+'n'])
             for game in originals + source_games for side in ('h', 'a')}
    for game in source_games:
        previous = original.get(game['id'])
        if previous and game['date'] < first:
            if not (game['clean'] and not previous['clean']) and len(game['refs']) <= len(previous['refs']):
                continue
        if previous:
            if (game['h'], game['a'], game['date']) != (previous['h'], previous['a'], previous['date']):
                raise ValueError(f'Disagreeing game identity for {game["id"]}')
            if previous['clean'] and not game['clean']:
                # Keep reconciled totals while allowing a late crew assignment.
                game = {**previous, 'refs': max((previous['refs'], game['refs']), key=len)}
            if len(previous['refs']) == 3 and len(game['refs']) < 3:
                game['refs'] = previous['refs']
        games[game['id']] = game
    logos = json.loads((ROOT / 'assets/team-logos/index.json').read_text())
    d1 = set(teams) | {row['file'][:-4] for row in logos if 'mens-basketball' in row['sports']}
    with (work / 'data/sched').open() as stream:
        for row in csv.DictReader(stream):
            if row['status_type_name'] != 'STATUS_FINAL' or not {row['home_id'], row['away_id']} <= d1:
                continue
            expected[row['game_id']] = {
                'date': row['game_date'], 'sides': [row['home_id'], row['away_id']],
                'neutral': row['neutral_site'] == 'true',
                'conference': row['conference_competition'] == 'true',
                'period': row['status_period'],
            }
    eastern = ZoneInfo('America/New_York')
    for event in (event for board in boards for event in board):
        competition = event['competitions'][0]
        sides = {side['homeAway']: side['team']['id'] for side in competition['competitors']}
        if event['status']['type']['name'] != 'STATUS_FINAL' or len(sides) != 2 or not set(sides.values()) <= d1:
            continue
        expected[event['id']] = {
            'date': datetime.fromisoformat(event['date']).astimezone(eastern).date().isoformat(),
            'sides': [sides['home'], sides['away']], 'neutral': bool(competition.get('neutralSite')),
            'conference': bool(competition.get('conferenceCompetition')),
            'period': str(competition['status'].get('period') or 2),
        }
    conferences = {key: value[0] for key, value in teams.items()}
    names = {key: value[1] for key, value in teams.items()}
    missing = []
    for gid, row in sorted(expected.items()):
        if gid in games or not set(row['sides']) <= teams.keys():
            continue
        home, away = row['sides']
        missing.append({'id': gid, 'date': datetime.combine(date.fromisoformat(row['date']), time(12), eastern).isoformat(),
                        'competitions': [{'competitors': [
                            {'homeAway': 'home', 'team': {'id': home}},
                            {'homeAway': 'away', 'team': {'id': away}},
                        ], 'neutralSite': row['neutral'], 'conferenceCompetition': row['conference'],
                            'status': {'period': int(float(row['period'] or 2))}}]})
    with ThreadPoolExecutor(max_workers=8) as pool:
        for game in pool.map(lambda event: summarize(event, conferences, names), missing):
            if game is not None:
                games[game['id']] = game
    for game in games.values():
        if game['p'] <= 0 or len(game['ht']) != 7 or len(game['at']) != 7:
            raise ValueError(f'Invalid game row {game["id"]}')
        if game['clean']:
            expected_fouls = (game['hf'], game['af'])
            counts = (game['ht'], game['at'])
            if tuple(map(sum, counts)) != expected_fouls and tuple(sum(r)-r[5] for r in counts) != expected_fouls:
                raise ValueError(f'Fouls do not reconcile for {game["id"]}')

    players_path = SITE / f'players-{SEASON}.json.gz'
    original_players = read_gzip(players_path)

    def player_key(row):
        return row['g'], row['t'], row['id']

    players = {player_key(row): row for row in original_players}
    fresh = read_gzip(work / f'expanded/players-{SEASON}.json.gz')
    if len(players) != len(original_players) or len(fresh) != len({player_key(row) for row in fresh}):
        raise ValueError('Duplicate player-game rows')
    existing_player_games = {row['g'] for row in original_players}
    for row in fresh:
        if row['g'] in games and (games[row['g']]['date'] >= first or row['g'] not in existing_player_games):
            players[player_key(row)] = row
    for row in players.values():
        game = games[row['g']]
        if (row['t'] not in (game['h'], game['a']) or row['p'] <= 0
                or sum(row['ct']) != row['c'] or sum(row['dt']) != row['d']):
            raise ValueError(f'Invalid player denominator or foul count in {row["g"]}')
    player_rows = list(players.values())
    reconcile(games.values(), player_rows)
    player_games = {row['g'] for row in player_rows}
    observed = sorted(games.keys())
    deferred = {
        'box': sorted(expected.keys() - games.keys()),
        'foulTypes': [gid for gid in observed if not games[gid]['clean']],
        'crews': [gid for gid in observed if len(games[gid]['refs']) != 3],
        'playerPossessions': [gid for gid in observed if gid not in player_games],
    }
    coverage = {'season': SEASON, 'sources': sources, 'finals': expected, 'deferred': deferred}
    if coverage != {key: value for key, value in previous_coverage.items() if key != 'retrievedAt'}:
        coverage['retrievedAt'] = datetime.now(ZoneInfo('UTC')).isoformat(timespec='seconds')
        coverage_path.write_text(json.dumps(coverage, separators=(',', ':'), sort_keys=True) + '\n')
    if games == original and player_rows == original_players:
        print('Officiating game and player rows are unchanged.')
        return

    meta_path = SITE / 'meta.json'
    meta = json.loads(meta_path.read_text())
    meta['through'] = max(g['date'] for g in games.values())
    meta['typesThrough'] = max(g['date'] for g in games.values() if g['clean'])
    meta['crewThrough'] = max(g['date'] for g in games.values() if len(g['refs']) == 3)
    meta['playersThrough'] = max(games[r['g']]['date'] for r in player_rows)
    season = next(row for row in meta['seasons'] if row['year'] == SEASON)
    season.update(games=len(games), clean=sum(g['clean'] for g in games.values()),
                  crew=sum(len(g['refs']) == 3 for g in games.values()), playerGames=len(player_games))
    print(f'Added {len(games)-len(original)} games through {meta["through"]}; {season}.')
    write_gzip(SITE / f'games-{SEASON}.json.gz',
               sorted(games.values(), key=lambda game: (game['date'], game['id']), reverse=True))
    if player_rows != original_players:
        write_gzip(players_path, player_rows)
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    today = datetime.now(ZoneInfo('America/New_York')).date()
    with TemporaryDirectory() as work:
        refresh(Path(work), today)
