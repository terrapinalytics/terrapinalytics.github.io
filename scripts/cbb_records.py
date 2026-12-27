"""Optional ESPN record overlay for the 2026–27 carousel. Never edit forecast inputs."""
from datetime import datetime
import json
import re
from urllib.request import urlopen
from zoneinfo import ZoneInfo

URL = 'https://site.api.espn.com/apis/v2/sports/basketball/mens-college-basketball/standings?season=2027&group='


def collect(fetch):
    records = {}
    for group in (2, 4, 7, 8, 23):
        payload = fetch(URL + str(group))
        leagues = [payload, *payload.get('children', [])]
        for league in leagues:
            for row in league.get('standings', {}).get('entries', []):
                stats = {s['name']: s.get('value') for s in row['stats']}
                pair = [stats.get(k) for k in ('wins', 'losses')]
                # College standings commonly report conference wins/losses
                # and display the overall record as a separate summary.
                for stat in row['stats']:
                    if stat.get('type') != 'total' and stat.get('name') != 'overall':
                        continue
                    match = re.fullmatch(r'(\d+)[–-](\d+)', str(stat.get('displayValue', stat.get('summary', ''))))
                    if match:
                        pair = list(map(int, match.groups()))
                        break
                if all(isinstance(n, (int, float)) and 0 <= n <= 50 and int(n) == n for n in pair):
                    records[str(row['team']['id'])] = list(map(int, pair))
        if fetch is read:
            print('Standings group', group, 'leagues', len(leagues), 'records', len(records))
            if group == 2:
                sample = next((r for l in leagues for r in l.get('standings', {}).get('entries', [])), None)
                if sample:
                    print('Standings fields', [(s.get('name'), s.get('type'), s.get('displayValue')) for s in sample['stats']][:24])
                else:
                    print('Standings keys', list(payload.keys()))
        if len(records) >= 300:
            break
    return records


def read(url):
    with urlopen(url, timeout=8) as response:
        return json.load(response)


def validated_records(teams, records):
    overlay = {}
    for team in teams:
        key = re.search(r'/(\d+)\.png$', team['logo'])[1]
        pair = records.get(key)
        original = list(map(int, team['record'].split('–')))
        if pair and all(v >= old for v, old in zip(pair, original)) and sum(pair) <= 45:
            overlay[team['school']] = '–'.join(map(str, pair))
    print('Basketball records validated', len(overlay), 'of', len(teams))
    if len(overlay) != len(teams):
        return {}
    return overlay


def build(site):
    path = site / 'assets/cbb-carousel/index.html'
    if not path.exists():
        return
    today = datetime.now(ZoneInfo('America/New_York')).date().isoformat()
    if not '2026-12-26' <= today <= '2027-04-30':
        return
    html = path.read_text()
    teams = json.loads(html.split('const [data,reports]=')[1].splitlines()[0].rstrip(';'))[0]
    try:
        records = collect(read)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print('::warning::Keeping saved basketball records', str(exc)[:150])
        return
    print('Standings sample Maryland', records.get('120'))
    overlay = validated_records(teams, records)
    if not overlay:
        print("::warning::Incomplete standings. Retaining all December 26 records.")
        return
    marker = 'const standings=null'
    if marker in html:
        path.write_text(html.replace(marker, 'const standings=' + json.dumps(dict(date=today, records=overlay)), 1))
