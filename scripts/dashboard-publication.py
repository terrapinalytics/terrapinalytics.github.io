"""Describe the dashboard snapshots in a Pages artifact and verify the live release."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
from importlib import import_module
import json
import os
from pathlib import Path
import subprocess
import time
from urllib.error import URLError
from urllib.parse import urljoin
from urllib.request import urlopen

MANIFEST = 'assets/dashboard-publication.json'

DATASETS = {
    'cbb-program-rankings': ['cbb-rankings/data.packed.txt', 'cbb-rankings/model.js', 'cbb-rankings/dashboard.js'],
    'athletics-spending-index': ['finance/escalation/explorer.html', 'finance/escalation/explorer_series.csv'],
    'championships': ['championships/data.packed.txt', 'championships/credits.csv'],
    'coaching': ['coaching/odds.json', 'coaching/departure_odds.csv'],
    'finance': ['finance/data.packed.txt', 'finance/comparison.packed.txt',
                'finance/fbs_ncaa_finances_FY2005_FY2025.csv', 'finance/fbs_eada_finances_FY2001_FY2025.csv'],
    'football-officiating': ['football-success/coverage.json'],
    'football-success': ['football-success/coverage.json'],
    'maryland-basketball-live': ['basketball-live/profiles.json'],
    'officiating': ['fouls/meta.json'],
    'program-rankings': ['coaching/rankings.json', 'coaching/ranking-evidence.json', 'coaching/source_registry.csv'],
    'recruiting': ['recruiting/data.js', 'recruiting/method.md'],
    'student-costs-current': ['articles/student-fee-dashboard/data.js',
                              'articles/student-fee-dashboard/P4_Student_Annual_Athletics_Cost.csv'],
    'student-costs-history': ['articles/student-fee-dashboard/history.html'],
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_json(site, name):
    return json.loads((site / 'assets' / name).read_bytes())


def build(site):
    notes = import_module('build-data-dates').build_notes()
    football = read_json(site, 'football-success/coverage.json')
    fouls = read_json(site, 'fouls/meta.json')
    profiles = read_json(site, 'basketball-live/profiles.json')
    current_football = football['bySeason'][-1]
    current_fouls = fouls['seasons'][-1]
    profile_meta = profiles['provenance']
    ratings = {}
    if cbbd := profiles.get('cbbd'):
        ratings['CBBD'] = {key: value for key, value in cbbd.items() if key != 'adjusted'}
        ratings['CBBD']['matchupTeams'] = len(cbbd['adjusted'])
    if profiles.get('ratingsDate'):
        ratings['Torvik'] = {'retrievedDate': profiles['ratingsDate'], 'ratedTeams': profiles['ratingsCount']}
    notes['maryland-basketball-live'] = f"National profiles contain D-I games through {profiles['through']}."
    notes['student-costs-current'] += ' Current schedule and ticket status vary by school.'

    football_dir = f"football-success/seasons/{current_football['season']}"
    football_sources = {'retrievedAt': football.get('retrievedAt'), 'currentSeason': current_football}
    foul_year = current_fouls['year']
    foul_sources = {'currentSeason': current_fouls}
    foul_assets = [f'fouls/games-{foul_year}.json.gz', f'fouls/players-{foul_year}.json.gz']
    detail_path = f'fouls/coverage-{foul_year}.json'
    if (site / 'assets' / detail_path).is_file():
        foul_detail = read_json(site, detail_path)
        foul_assets.append(detail_path)
        foul_sources.update(sources=foul_detail['sources'], retrievedAt=foul_detail['retrievedAt'],
                            expectedCompletedGames=len(foul_detail['finals']),
                            deferred={key: len(ids) for key, ids in foul_detail['deferred'].items()})

    details = {
        'football-officiating': football_sources,
        'football-success': football_sources,
        'maryland-basketball-live': {**profile_meta, 'observedTeams': len(profiles['teams']),
                                     'adjustedRatings': ratings,
                                     'liveGameFeed': 'https://terrapinalytics-basketball-feed.terrapinalytics.workers.dev/health'},
        'officiating': foul_sources,
    }
    extra_assets = {
        'football-officiating': [f'{football_dir}/{name}' for name in
                                 ('penalties.json', 'penalties-ACC.json', 'penalties-Big12.json', 'penalties-SEC.json')],
        'football-success': [f'{football_dir}/benchmark.json.gz', f'{football_dir}/teams/120.json'],
        'officiating': foul_assets,
    }
    result = {
        'commit': os.getenv('GITHUB_SHA') or subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
        'generatedAt': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'datasets': {},
    }
    for slug, names in DATASETS.items():
        paths = [f'assets/{name}' for name in names + extra_assets.get(slug, [])]
        result['datasets'][slug] = {'coverage': notes[slug], **details.get(slug, {}),
                                    'assets': {path: digest((site / path).read_bytes()) for path in paths}}
    research = site / 'assets/research'
    if research.is_dir():
        files = ('catalog.json', 'quality.json', 'finance-coverage.json', 'contracts.json', 'backtest.json')
        result['datasets']['research-platform'] = {
            'coverage': 'Derived snapshots; source-specific coverage and limitations in quality.json.',
            'assets': {f'assets/research/{name}': digest((research / name).read_bytes()) for name in files},
        }
    data = (json.dumps(result, indent=2, ensure_ascii=False) + '\n').encode()
    (site / MANIFEST).write_bytes(data)
    if output := os.getenv('GITHUB_OUTPUT'):
        with Path(output).open('a') as stream:
            stream.write(f'sha256={digest(data)}\n')


def verify(url, expected):
    base = url.rstrip('/') + '/'

    def fetch(path):
        with urlopen(urljoin(base, path) + '?release=' + expected, timeout=20) as response:
            return response.read()

    for attempt in range(6):
        try:
            data = fetch(MANIFEST)
            if digest(data) != expected:
                raise ValueError('Live manifest belongs to a different release')
            assets = {path: sha for item in json.loads(data)['datasets'].values()
                      for path, sha in item['assets'].items()}

            def check(item):
                path, sha = item
                if digest(fetch(path)) != sha:
                    raise ValueError(f'Live asset differs from the release manifest: {path}')

            with ThreadPoolExecutor(max_workers=8) as pool:
                list(pool.map(check, assets.items()))
            print(f'Verified the live Pages manifest and {len(assets)} published assets.')
            return
        except (URLError, TimeoutError, ValueError) as error:
            if attempt == 5:
                raise
            print(f'Waiting for Pages to serve the release: {error}', flush=True)
            time.sleep(10)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('build').add_argument('site', type=Path)
    check = commands.add_parser('verify')
    check.add_argument('url')
    check.add_argument('sha256')
    args = parser.parse_args()
    if args.command == 'build':
        build(args.site)
    else:
        verify(args.url, args.sha256)
