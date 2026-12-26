"""Capture only scheduled Maryland games. Never substitute a post-tip response."""
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.request import urlopen

feed = 'https://terrapinalytics-basketball-feed.terrapinalytics.workers.dev'
def get(path):
    with urlopen(feed + path, timeout=35) as r:
        return json.load(r)

def now():
    return datetime.now(timezone.utc)

def capture(event, profiles):
    tip = datetime.fromisoformat(event['date'].replace('Z', '+00:00'))
    if not now() < tip <= now() + timedelta(hours=12):
        return
    game = event['competitions'][0]
    if game['status']['type']['state'] != 'pre':
        return
    gid = event['id']
    ids = [x['team']['id'] for x in game['competitors']]
    if not (gid.isdigit() and len(set(ids)) == 2 and '120' in ids and all(i.isdigit() for i in ids)):
        raise ValueError('Unexpected schedule')
    samples = {i:get('/benchmarks?event='+gid+'&team='+i) for i in ids}
    if not all(isinstance(v.get('players'),dict) for v in samples.values()):
        raise ValueError('Benchmarks missing')
    summary = get('/summary?event='+gid)
    match = summary['header']['competitions'][0]
    if str(summary['header']['id']) != gid or match['status']['type']['state'] != 'pre' or now() >= min(tip,datetime.fromisoformat(match['date'].replace('Z','+00:00'))):
        return
    data = dict(captured=now().isoformat(),event=event,profiles=profiles,benchmarks=samples,
                officials=summary.get('officials') or summary.get('gameInfo',{}).get('officials'),
                rosters=summary.get('rosters') or summary.get('boxscore',{}).get('players'))
    folder = Path('pregame')
    folder.mkdir(exist_ok=True)
    (folder/(gid+'.json')).write_text(json.dumps(data,separators=(',',':')))

if __name__ == '__main__':
    profiles = json.loads(Path('assets/basketball-live/profiles.json').read_text())
    for event in get('/teams/120/schedule')['events']:
        capture(event,profiles)
