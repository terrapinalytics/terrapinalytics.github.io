"""Refresh Maryland in the original NCAA filing dashboard after any base panel rebuild."""
import base64
import csv
import gzip
import json
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[1] / 'assets' / 'finance'
path = root / 'sport-detail-ncaa.packed.txt'
data = json.loads(gzip.decompress(base64.b64decode(path.read_bytes())))
catalogs = data['catalogs']
standard = catalogs['NCAA filing · Football']
data['records'] = [r for r in data['records'] if r['s'] != 'Maryland']
rows = {}
with (root / 'maryland-mfrs.csv').open(encoding='utf-8') as f:
    for item in csv.DictReader(f):
        year, scope, key = int(item['fy']), item['scope'], item['metric']
        if scope in ('Department total', 'Non-program specific'):
            scope += ' (Maryland only)'
        source = 'NCAA filing · ' + scope
        catalog = catalogs.setdefault(source, {})
        if key.startswith('nlegacy'):
            catalog.setdefault(key, dict(label=item['source_label'] + ' (through FY2014)',
                                         group='Expenses' if item['measure']=='Expense' else 'Revenue', unit='usd'))
        else:
            catalog.setdefault(key, standard[key])
        r = rows.setdefault((year, source), dict(a=source, s='Maryland', c='Big Ten', y=year,
            status='Maryland MFRS', source='', metricSources={}, metricStatus={}))
        if key in r:
            raise ValueError((source, year, key))
        r[key] = float(item['usd'])
        r['metricStatus'][key] = f"Maryland MFRS p. {item['pdf_page']} · {item['basis']}"
for (year, source), r in rows.items():
    for measure in ('REVENUE','EXPENSE'):
        total = 'nTOTAL_' + measure
        if total not in r or (year < 2017 and len(r) <= 10):
            continue
        group = 'Revenue' if measure == 'REVENUE' else 'Expenses'
        parts = sum(r[k] for k, meta in catalogs[source].items() if k in r and
                    meta['group']==group and k not in (total,'n12A','n12B','n12C'))
        if abs(parts - r[total]) > 0.005:
            raise ValueError((source, year, total, parts, r[total]))
if len(rows) != 350 or sum(len(r['metricStatus']) for r in rows.values()) != 7834:
    raise ValueError('Unexpected coverage. Review the audit before changing this snapshot.')
data['records'].extend(rows.values())
if '--check' in sys.argv:
    if data != json.loads(gzip.decompress(base64.b64decode(path.read_bytes()))):
        sys.exit('Rebuild Maryland filing data')
else:
    raw = json.dumps(data, ensure_ascii=False, separators=(',',':'), allow_nan=False).encode()
    path.write_bytes(base64.b64encode(gzip.compress(raw, mtime=0)) + b'\n')
