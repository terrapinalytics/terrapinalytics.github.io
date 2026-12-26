"""Check one school at a time. Run with --help. Currency is exact to cents."""
import argparse
import csv
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1] / 'assets' / 'finance'
DEPT = 'Department total'
OTHER = 'Other sports (combined)'
PROGRAMS = ('Football','Men’s basketball','Women’s basketball',OTHER,'Non-program specific')
PARTS = {'n12A','n12B','n12C'}
OLD = ('1 3 7 8 10 2 4 legacy8 legacy9 11 14 15 16 legacy14 18 TOTAL_REVENUE '
       '20 21 22 23 24 25 26 27 28 29 30 31 32 legacy30 33 36 37 38 40 TOTAL_EXPENSE').split()


def normalize(year, code):
    """Map filing IDs. Keep historical transfers outside the operating statement."""
    if code in ('TOTAL_REV','TOTAL_REVENUE'):
        return 'nTOTAL_REVENUE'
    if code in ('TOTAL','TOTAL_EXPENSE'):
        return 'nTOTAL_EXPENSE'
    if year < 2015:
        if code in ('37','38'):
            return None
        if not code.isdigit() or not 1 <= int(code) <= len(OLD):
            raise ValueError(code)
        return 'n' + OLD[int(code)-1]
    if year == 2015:
        code = {'39':'40','40':'TOTAL_EXPENSE'}.get(code,code)
    return 'n' + code


def read(path):
    with open(path, encoding='utf-8-sig', newline='') as f:
        yield from csv.DictReader(f)


def audit(records, years, schema, summary_only=False, expected=None):
    issues = []
    def flag(level, check, scope='', metric='', delta=''):
        issues.append((y,level,check,scope,metric,delta))
    data = defaultdict(lambda: defaultdict(dict))
    seen = set()
    for r in records:
        y = int(r['fy'])
        s, k = r['scope'].strip(), r['metric'].strip()
        if (y,s,k) in seen:
            flag('error','duplicate',s,k)
            continue
        seen.add((y,s,k))
        if not s or not r['source_label'].strip() or not r['basis'].strip() or not re.fullmatch(
                r'[1-9]\d*(?:[-, ]+[1-9]\d*)*',r['pdf_page'].strip()):
            flag('error','source reference',s,k)
        if not r['usd'].strip():
            flag('review','blank',s,k)
            continue
        try:
            v = Decimal(r['usd'])
            if not v.is_finite() or v != v.quantize(Decimal('.01')):
                raise InvalidOperation
        except InvalidOperation:
            flag('error','invalid dollars',s,k)
            continue
        if k not in schema.get(y,{}):
            flag('review','outside reference form',s,k)
        elif schema[y][k] != r['measure']:
            flag('error','measure mismatch',s,k)
        data[y][s][k] = v
    for y in sorted(set(years) | set(data)):
        d = data[y]
        if not d:
            flag('error','missing report')
            continue
        if y not in schema:
            flag('error','review new form')
            continue
        teams = sorted(set(d) - set(PROGRAMS) - {DEPT})
        if not summary_only and not teams:
            flag('error','missing team schedules')
        if expected is not None:
            for s,k in sorted(expected.get(y,set()) - {(s,k) for s in d for k in d[s]}):
                flag('error','missing expected cell',s,k)
        for s in (DEPT,)+PROGRAMS:
            if s not in d:
                flag('error','missing scope',s)
        for k in sorted(set(schema[y]) | set().union(*(v.keys() for v in d.values()))):
            missing = [s for s in (DEPT,)+PROGRAMS if k not in d.get(s,{})]
            if missing:
                flag('review' if len(missing)==6 else 'error','missing summary line',', '.join(missing),k)
            else:
                gap = d[DEPT][k] - sum(d[s][k] for s in PROGRAMS)
                if gap:
                    flag('error','department less programs',DEPT,k,gap)
            if not summary_only and k in d.get(OTHER,{}):
                gap = d[OTHER][k] - sum(d[t].get(k,0) for t in teams)
                if gap:
                    flag('error','other sports less schedules',OTHER,k,gap)
        for s,items in d.items():
            for measure in ('Revenue','Expense'):
                total = 'nTOTAL_'+measure.upper()
                detail = [v for k,v in items.items() if k != total and k not in PARTS
                          and schema[y].get(k)==measure]
                if total not in items:
                    flag('error' if s not in teams or sum(detail) else 'review','missing total',s,total)
                elif items[total] != sum(detail):
                    flag('error','total less detail',s,total,items[total]-sum(detail))
            if PARTS.intersection(items) and items.get('n12') != sum(items.get(k,0) for k in PARTS):
                flag('error','distribution breakdown',s,'n12')
    return issues


def reference(path):
    schema = defaultdict(dict)
    for r in read(path):
        if r['scope']==DEPT:
            schema[int(r['fy'])][r['metric']] = r['measure']
    return schema


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('input',type=Path,help='One normalized school CSV')
    p.add_argument('--controls',type=Path,help='Additional catch-all rows only')
    p.add_argument('--reference',type=Path,default=ROOT/'maryland-mfrs.csv')
    p.add_argument('--expected',type=Path,help='Independent fy,scope,metric checklist')
    p.add_argument('--first',type=int,required=True)
    p.add_argument('--last',type=int,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--summary-only',action='store_true')
    args = p.parse_args()
    if args.first > args.last:
        p.error('Invalid fiscal range')
    rows = list(read(args.input))
    if args.controls:
        rows.extend(read(args.controls))
    expected = defaultdict(set)
    if args.expected:
        for r in read(args.expected):
            expected[int(r['fy'])].add((r['scope'],r['metric']))
    issues = audit(rows,range(args.first,args.last+1),reference(args.reference),args.summary_only,expected)
    with args.out.open('w',newline='',encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['fy','severity','check','scope','metric','difference_usd'])
        w.writerows(issues)
    errors = sum(i[1]=='error' for i in issues)
    print(len(rows),'values,',errors,'errors,',len(issues)-errors,'for review')
    raise SystemExit(1 if errors else 2 if issues else 0)
