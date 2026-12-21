"""Deterministic public-data research triage. No LLM, API credentials or writes to assets."""
import argparse
import base64
import csv
import gzip
import hashlib
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ('total_revenue_usd', 'total_expenditure_usd', 'football_expenditure_usd')


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def val(row, key):
    x = row.get(key)
    return None if x in (None, '') else float(x)


def finance(eada, ncaa):
    by = {}
    coverage = []
    for name, rows in (('EADA', eada), ('NCAA', ncaa)):
        idx = {}
        by_year = defaultdict(list)
        for r in rows:
            key = (r['school'], int(r['fiscal_year']))
            if key in idx:
                raise ValueError(f'duplicate {name} school/fiscal year')
            idx[key] = r
            by_year[key[1]].append(r)
        by[name] = idx
        for year, rr in sorted(by_year.items()):
            coverage.append(dict(source=name, year=year, rows=len(rr),
                                 statuses=dict(Counter(r['data_status'] for r in rr)),
                                 present={f:sum(val(r,f) is not None for r in rr) for f in FIELDS}))
    gaps = []
    comparable = Counter()
    for key in sorted(by['EADA'].keys() & by['NCAA'].keys()):
        a,b = by['EADA'][key],by['NCAA'][key]
        if a['data_status'] != 'available' or b['data_status'] != 'available':
            continue
        for f in FIELDS:
            if f == 'football_expenditure_usd' and b.get('football_expenditure_valid_for_comparison') != 'true':
                continue
            x,y = val(a,f),val(b,f)
            if x is None or y is None:
                continue
            comparable[f] += 1
            d = abs(x-y)
            share = d/max(abs(x),abs(y),1)
            if d >= 5_000_000 and share >= .20:
                gaps.append(dict(school=key[0], fiscal_year=key[1], field=f, eada=x,ncaa=y,
                                 abs_gap=d, gap_share=round(share,4),
                                 eada_source=a['source_url'],ncaa_source=b['source_url']))
    return coverage, sorted(gaps,key=lambda r:(-r['fiscal_year'],-r['abs_gap'],r['school'],r['field'])),dict(comparable)


def basketball(schools, finance_end, season_end, class_end):
    coverage = []
    by_year = defaultdict(list)
    candidates = []
    for s in schools:
        h = {int(r['year']):r for r in s['history']}
        if len(h)!=len(s['history']):
            raise ValueError('duplicate basketball season')
        for y,r in h.items():
            by_year[y].append(r)
        window = range(season_end-9, season_end+1)
        attendance_missing = [y for y in window if h.get(y,{}).get('attendance') is None]
        finance_missing = [y for y in range(finance_end-4,finance_end+1) if h.get(y,{}).get('revenue') is None]
        salaries = {int(x['year']):x for x in s['salaryHistory']}
        salary_missing = [y for y in range(season_end-4,season_end+1) if salaries.get(y,{}).get('percentile') is None]
        recruiting = {int(x['year']):x for x in s['recruiting']}
        recruiting_missing = [y for y in range(class_end-4,class_end+1) if recruiting.get(y,{}).get('top100') is None]
        candidates.append(dict(school=s['school'],rank=s['benchmark']['rank'],
                               attendance_missing=attendance_missing,revenue_missing=finance_missing,
                               salary_percentile_missing=salary_missing,recruiting_top100_missing=recruiting_missing))
    for y,rr in sorted(by_year.items()):
        coverage.append(dict(season_end=y,rows=len(rr),attendance=sum(r.get('attendance') is not None for r in rr),
                             revenue=sum(r.get('revenue') is not None for r in rr),
                             tournament_bid=sum(r.get('bid') is not None for r in rr)))
    return coverage,sorted(candidates,key=lambda x:(x['school']!='Maryland',x['rank']))


def contract_queue(schools, contracts):
    # School-level coverage, not a claim about current incumbents.
    by_school = defaultdict(list)
    for r in contracts:
        if r['sport']=='MBB':
            by_school[r['school']].append(r)
    queue=[]
    for s in schools:
        rows=sorted(by_school.get(s['school'],[]),key=lambda r:r['announced'],reverse=True)
        latest=rows[0] if rows else {}
        missing=[k for k in ('annual_pay_usd','buyout_usd','term') if not latest.get(k)]
        if missing:
            queue.append(dict(school=s['school'],rank=s['benchmark']['rank'],missing=missing,
                              latest_evidence_date=latest.get('announced'),latest_evidence_url=latest.get('source_url'),
                              latest_evidence_coach=latest.get('coach'),evidence_count=len(rows)))
    return sorted(queue,key=lambda x:(x['school']!='Maryland',x['rank']))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    paths=[ROOT/'assets/finance/fbs_eada_finances_FY2001_FY2025.csv',
           ROOT/'assets/finance/fbs_ncaa_finances_FY2005_FY2025.csv',
           ROOT/'assets/cbb-rankings/data.packed.txt',ROOT/'research-platform/contracts.csv']
    cbb=json.loads(gzip.decompress(base64.b64decode(paths[2].read_bytes())))
    cover,flags,counts=finance(read_csv(paths[0]),read_csv(paths[1]))
    bc,bg=basketball(cbb['schools'],cbb['financeEnd'],cbb['seasonEnd'],cbb['classEnd'])
    cq=contract_queue(cbb['schools'],read_csv(paths[3]))
    out=dict(input_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
             finance_coverage=cover,finance_pairs_screened=counts,finance_definition_review=flags,
             cbb_coverage=bc,cbb_gaps=bg,mbb_contract_queue=cq,
             note='Finance flags are definition-review leads, not errors. EADA and NCAA use different reporting scopes; comparison uses exact school name/fiscal year, available status, and explicit NCAA football comparability. Missing is not zero. Salary percentile is not dollars. Latest evidence may be superseded. No licensed data ingested.')
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(out,indent=2,allow_nan=False)+'\n')
    lines=['## Automated research triage','',
           f'- {sum(counts.values()):,} school/year/field comparisons; {len(flags):,} definition-review flags (≥$5M and ≥20% of larger amount).',
           f'- Entire attendance seasons missing: {", ".join(str(x["season_end"]) for x in bc if x["attendance"]==0)} (check source availability and historical reporting policy).',
           f'- {len(bg)} basketball programs checked; {sum(bool(x["attendance_missing"]) for x in bg)} with 10-year attendance gaps; {sum(bool(x["revenue_missing"]) for x in bg)} with five-year revenue gaps; {sum(bool(x["salary_percentile_missing"]) for x in bg)} with five-year salary percentile gaps.',
           f'- {len(cq)} basketball programs lack at least one contract evidence field in the latest retained record.',
           '- Full machine-readable audit in the research-triage artifact. No discrepancies automatically overwritten.',
           '', '### First five contract research priorities']
    lines.extend(f'- {x["school"]}: {", ".join(x["missing"])}' for x in cq[:5])
    lines.extend(['','### Five most recent large finance gaps'])
    lines.extend(f'- {x["school"]} FY{x["fiscal_year"]}: {x["field"]}, difference ${x["abs_gap"]:,.0f} (review definitions)' for x in flags[:5])
    text='\n'.join(lines)+'\n'
    print(text)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f:f.write(text)

if __name__=='__main__':
    main()
