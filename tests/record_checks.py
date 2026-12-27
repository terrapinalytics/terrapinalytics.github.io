"""Check ESPN refresh guards without depending on network access."""
import json
import re
import runpy
from pathlib import Path


def check():
    api = runpy.run_path('scripts/cbb_records.py')
    source = Path('assets/cbb-carousel/index.html').read_text()
    teams, reports = json.loads(source.split('const [data,reports]=')[1].splitlines()[0].rstrip(';'))
    assert len(teams) == len({t['school'] for t in teams}) == 79
    assert not any('private review only' in str(r).lower() for r in reports)
    for t in teams:
        if t['status'] == 'Forecast':
            assert 0 <= int(t['mar14_pct']) <= int(t['apr06_pct']) <= 100
    entries = [{'team': {'id': re.search(r'/(\d+)\.png$', t['logo'])[1]},
                'stats': [{'name': 'wins', 'value': 16}, {'name': 'losses', 'value': 9}]}
               for t in teams]
    def sample(url):
        return {'children': [{'standings': {'entries': entries}}]}
    def overlay():
        return api['validated_records'](teams, api['collect'](sample))
    assert len(overlay()) == 79
    entries[0]['stats'].append({'name': 'overall', 'type': 'total', 'displayValue': '17-9'})
    assert overlay()[teams[0]['school']] == '17–9'
    entries[0]['stats'].pop()
    entries[0]['stats'][0]['value'] = 0
    assert not overlay()
    entries.pop(0)
    assert not overlay()
    print('Basketball record and forecast guards passed')
