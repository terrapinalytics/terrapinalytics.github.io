"""Build research-ready, review-only evidence packets from committed public source data."""
import argparse
import base64
import csv
import gzip
import hashlib
import html
import json
import math
import os
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

ROOT=Path(__file__).resolve().parents[1]
CBB=ROOT/'assets/cbb-rankings/data.packed.txt'
PATHS=[CBB, ROOT/'assets/finance/fbs_eada_finances_FY2001_FY2025.csv',
       ROOT/'assets/finance/fbs_ncaa_finances_FY2005_FY2025.csv',ROOT/'research-platform/contracts.csv',
       ROOT/'assets/fouls/meta.json',ROOT/'assets/football-success/coverage.json']
VERSION='research-packet-v1'


def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p, x):p.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+'\n')
def write_csv(p,rows):
    if not rows:raise ValueError('Empty output '+p.name)
    with p.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)


def eligible(schools, completed):
    """Matched samples only; lagged revenue uses year-2 as conservative timing proxy."""
    years=defaultdict(list)
    for s in schools:
        h={int(r['year']):r for r in s['history']}
        if len(h)!=len(s['history']):raise ValueError('duplicate school-season')
        for y,r in h.items():
            if y>completed or y==2020 or 2020 in range(y-3,y):continue
            prior=[h.get(y-i,{}).get('bid') for i in (1,2,3)]
            rev=h.get(y-2,{}).get('revenue')
            if r.get('bid') not in (0,1) or any(v not in (0,1) for v in prior):continue
            if rev is None or not math.isfinite(rev) or rev<=0:continue
            years[y].append(dict(school=s['school'],season=y,actual=int(r['bid']),prior=sum(prior),revenue=rev))
    rows=[]
    for y,rr in sorted(years.items()):
        if len(rr)<40:continue
        m=median(r['revenue'] for r in rr)
        for r in rr:rows.append(dict(**r,high_revenue=int(r['revenue']>=m)))
    return rows


def forecast(rows):
    """Expanding dates; empirical-Bayes smoothing fixed in advance, no tuned thresholds."""
    preds=[]
    for y in sorted({r['season'] for r in rows}):
        train=[r for r in rows if r['season']<y]
        test=[r for r in rows if r['season']==y]
        if len(train)<150 or len({r['season'] for r in train})<3:continue
        global_rate=mean(r['actual'] for r in train)
        bins=defaultdict(list);joint=defaultdict(list)
        for r in train:
            bins[r['prior']].append(r['actual'])
            joint[r['prior'],r['high_revenue']].append(r['actual'])
        for r in test:
            b=bins[r['prior']]
            p=(sum(b)+10*global_rate)/(len(b)+10)
            j=joint[r['prior'],r['high_revenue']]
            q=(sum(j)+10*p)/(len(j)+10)
            preds.append(dict(**r,prior3_forecast=r['prior']/3,history_forecast=p,
                              history_revenue_forecast=q,train_n=len(train),train_through=max(t['season'] for t in train)))
    return preds


def aggregate(preds):
    names=['prior3_forecast','history_forecast','history_revenue_forecast']
    def stat(rows):
        return {n:round(mean((r[n]-r['actual'])**2 for r in rows),6) for n in names}
    if not preds:raise ValueError('Insufficient rolling data')
    by=[]
    for y in sorted({r['season'] for r in preds}):
        p=[r for r in preds if r['season']==y]
        by.append(dict(season=y,n=len(p),**stat(p)))
    recent=sorted({r['season'] for r in preds})[-5:]
    byschool=defaultdict(list)
    for r in preds:
        if r['season'] in recent:byschool[r['school']].append(r)
    leads=[]
    for s,p in byschool.items():
        if len(p)<3:continue
        actual=sum(r['actual'] for r in p);expected=sum(r['history_revenue_forecast'] for r in p)
        leads.append(dict(school=s,n=len(p),first_season=min(r['season'] for r in p),last_season=max(r['season'] for r in p),
                          observed_bids=actual,expected_bids=round(expected,4),bid_delta=round(actual-expected,4)))
    leads.sort(key=lambda r:(-abs(r['bid_delta']),r['school']))
    return dict(n=len(preds),first_season=min(r['season'] for r in preds),last_season=max(r['season'] for r in preds),
                brier=stat(preds),by_season=by,recent_eligible_seasons=recent,program_leads=leads)


def chart(p,title,subtitle,rows,maximum,fmt):
    """Standalone static research figure, no browser or plotting dependency."""
    width=900;height=120+len(rows)*48
    elements=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
              '<rect width="100%" height="100%" fill="white"/>',
              f'<text x="24" y="32" font-family="sans-serif" font-weight="bold" font-size="22">{html.escape(title)}</text>',
              f'<text x="24" y="58" font-family="sans-serif" font-size="13">{html.escape(subtitle)}</text>']
    for i,(label,value) in enumerate(rows):
        y=85+i*48; w=450*abs(value)/maximum
        elements.extend([f'<text x="24" y="{y+19}" font-family="sans-serif" font-size="14">{html.escape(label)}</text>',
                         f'<rect x="330" y="{y}" width="{w:.3f}" height="26" fill="#32698b"/>',
                         f'<text x="{340+w:.3f}" y="{y+19}" font-family="sans-serif" font-size="14">{html.escape(fmt(value))}</text>'])
    elements.append('</svg>');p.write_text('\n'.join(elements))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--audit',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);ap.add_argument('--previous',type=Path);ap.add_argument('--previous-model',type=Path)
    a=ap.parse_args()
    audit=json.loads(a.audit.read_text())
    for path,expected in audit['input_sha256'].items():
        if digest(ROOT/path)!=expected:raise ValueError('Audit/source mismatch: '+path)
    inputs={str(p.relative_to(ROOT)):digest(p) for p in PATHS}
    prev=json.loads(a.previous.read_text()) if a.previous and a.previous.exists() else {}
    changes=[p for p,h in inputs.items() if prev.get('inputs',{}).get(p)!=h]
    cbb=json.loads(gzip.decompress(base64.b64decode(CBB.read_bytes())))
    reuse=bool(a.previous_model and a.previous_model.exists() and prev.get('inputs',{}).get(str(CBB.relative_to(ROOT)))==inputs[str(CBB.relative_to(ROOT))] and prev.get('code_sha256')==digest(Path(__file__)) and prev.get('outputs',{}).get('bid-model.json')==digest(a.previous_model))
    result=json.loads(a.previous_model.read_text()) if reuse else aggregate(forecast(eligible(cbb['schools'],cbb['seasonEnd'])))
    a.out.mkdir(parents=True,exist_ok=True)
    write_csv(a.out/'bid-validation.csv',result['by_season'])
    write_csv(a.out/'bid-research-leads.csv',result['program_leads'])
    dump(a.out/'bid-model.json',result)
    names={'prior3_forecast':'Raw previous-three bid rate','history_forecast':'Calibrated prior bid history','history_revenue_forecast':'History + lagged revenue'}
    b=result['brier']
    chart(a.out/'bid-model.svg','Historical CBB tournament bid prediction',
          f"Matched rolling test: n={result['n']:,}, seasons {result['first_season']}–{result['last_season']}; Brier loss (lower is better)",
          [(names[k],v) for k,v in b.items()],max(max(b.values()),.01),lambda v:f'{v:.3f}')
    leads=result['program_leads'][:10]
    chart(a.out/'bid-research-leads.svg','Largest recent absolute bid deviations',
          'Five latest eligible target seasons; exploratory program-level leads (not coach effects)',
          [(f"{r['school']} ({r['bid_delta']:+.2f})",abs(r['bid_delta'])) for r in leads],
          max(max(abs(r['bid_delta']) for r in leads),.01),lambda v:f'{v:.2f}')
    foul=json.loads((ROOT/'assets/fouls/meta.json').read_text());football=json.loads((ROOT/'assets/football-success/coverage.json').read_text())
    method='Retrospective fixed 79-program panel; three prior consecutive bid outcomes, latest available fiscal revenue lagged two years as a release-timing proxy (not verified publication date), yearly median peer bins and expanding training seasons strictly before targets. Both models calibrated with fixed shrinkage of 10 observations. Matched observations only; excludes 2020 and windows containing it. Selection, survivorship, revenue endogeneity and multiple-comparison bias remain; no causal coach inference.'
    lines=['# Terrapinalytics research production packet','',f"Source CBB snapshot: {cbb['asOf']}; completed season {cbb['seasonEnd']}.",
           f'Changed source files relative to previous retained packet: {len(changes)}.' if prev else 'Initial baseline packet; no previous cached manifest.',
           'CBB model reused from verified prior packet.' if reuse else 'CBB model recalculated from committed inputs.',
           '', '## Research finding: Does lagged revenue improve bid prediction?',
           f"Matched rolling validation: {result['n']:,} school-seasons ({result['first_season']}–{result['last_season']}).",
           '| Forecast | Brier loss |','|---|---:|']+[f'| {names[k]} | {v:.4f} |' for k,v in b.items()]
    delta=b['history_forecast']-b['history_revenue_forecast']
    lines += ['',f"Lagged revenue {'reduced' if delta>0 else 'increased' if delta<0 else 'did not change'} Brier loss by {abs(delta):.4f} relative to calibrated bid history. No significance claim.",
              '',method,'','## Candidate research leads (not publication-ready rankings)',
              'Five most recent eligible target seasons: '+', '.join(map(str,result['recent_eligible_seasons']))+'. Gaps follow from the 2020 exclusion.',
              '| Program | Seasons | Actual bids | Expected bids | Delta |','|---|---:|---:|---:|---:|']
    lines += [f"| {r['school']} | {r['n']} | {r['observed_bids']} | {r['expected_bids']:.2f} | {r['bid_delta']:+.2f} |" for r in leads]
    lines += ['','## Data quality and source checks',
              f"- Finance: {sum(audit['finance_pairs_screened'].values()):,} matched field comparisons; {len(audit['finance_definition_review']):,} definition-review leads, NOT confirmed errors.",
              f"- Missing entire CBB attendance seasons: {', '.join(str(r['season_end']) for r in audit['cbb_coverage'] if r['attendance']==0)}.",
              f"- MBB contract evidence gaps: {len(audit['mbb_contract_queue'])} schools. Current incumbents and primary terms must be confirmed.",
              f"- Football coverage through {football['asOf']}; officiating through {foul['through']} (foul types {foul['typesThrough']}); use existing dashboard coverage metadata before drawing game-level conclusions.",
              '', '## Editorial next step','Review the model comparison and recurring program deviations. Verify context and multiple-testing risks independently. Do not publish directly from this automated packet; raw/licensed coaching inputs are excluded. The private KPOE/CSOE workflow is separate.',
              '', 'Inputs and hashes: manifest.json. Chart data: the two CSVs and bid-model.json.']
    (a.out/'research-brief.md').write_text('\n'.join(lines)+'\n')
    dump(a.out/'manifest.json',dict(version=VERSION,inputs=inputs,code_sha256=digest(Path(__file__)),
        changed_sources=changes,model_reused=reuse,source_as_of=cbb['asOf'],method=method,
        outputs={p.name:digest(p) for p in sorted(a.out.iterdir()) if p.is_file() and p.name!='manifest.json'}))
    print('\n'.join(lines))
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f:f.write('\n'.join(lines)+'\n')

if __name__=='__main__':main()
