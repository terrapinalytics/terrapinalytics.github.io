"""Build the dashboard pack from the championship inventory."""
import argparse
import base64
import csv
import gzip
import json
from pathlib import Path

ROOT = Path('assets/championships')
FIELDS = {'Season': 'y', 'School': 's', 'Sport': 'p', 'Gender': 'g', 'Type': 't',
          'Shared': 'h', 'Membership': 'm', 'Primary source': 'u', 'Audit status': 'v'}


def main(check):
    path = ROOT / 'data.packed.txt'
    data = json.loads(gzip.decompress(base64.b64decode(path.read_bytes())))
    with (ROOT / 'credits.csv').open(newline='', encoding='utf-8-sig') as stream:
        inventory = list(csv.DictReader(stream))
    seen = set()
    records = []
    for row in inventory:
        key = tuple(row[field] for field in ('Season', 'School', 'Sport', 'Gender', 'Type'))
        if key in seen or not row['Primary source'].startswith('https://'):
            raise ValueError(f'Duplicate or unsourced championship: {key}')
        seen.add(key)
        record = {key: row[field] for field, key in FIELDS.items()}
        record['k'] = data['tiers'][row['Sport']]
        record['w'] = float(row['Weighted points'])
        records.append(record)
    if check:
        if data['records'] != records:
            raise ValueError('Championship dashboard pack differs from the title inventory')
    else:
        data['records'] = records
        data['note'] = f'{len(records)} championship credits with row-level sources. The current season is in progress.'
        path.write_bytes(base64.b64encode(gzip.compress(
            json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode(), mtime=0)) + b'\n')
    print(f'Verified {len(records)} championship credits.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    main(parser.parse_args().check)
