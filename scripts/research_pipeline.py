"""Build reusable research snapshots from existing distributable site data.
No external API, paid credits, or credentials required. Run from repository root.
"""
import argparse, base64, csv, gzip, hashlib, json, math, sqlite3, statistics
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
A=ROOT/'assets'
S=ROOT/'research-platform'
INPUTS={
 'eada': 'finance/fbs_eada_finances_FY2001_FY2025.csv',
 'ncaa': 'finance/fbs_ncaa_finances_FY2005_FY2025.csv',
 'cbb': 'cbb-rankings/data.packed.txt',
 'srs': 'coaching/historical-srs-ranks.csv',
 'leads':'coaching/departure_odds.csv',
 'sources':'coaching/source_registry.csv',
 'conflicts':'finance/historical_coaching_compensation_conflicts.csv',
 'football':'football-success/coverage.json',
 'fouls':'fouls/meta.json',
}
def csvrows(p):
    with p.open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))
def num(s):
    if s is None or s=='': return None
    n=float(s)
    if not math.isfinite(n): raise ValueError('non-finite numeric input')
    return n
def encode(x): return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def write(out,name,obj):
    p=out/name; p.write_text(encode(obj)+'\n',encoding='utf-8')
def dateval(s): return date.fromisoformat(s[:10])
def freshness(s,today,limit):
    days=(today-dateval(s)).days
    if days<0: raise ValueError(f'future coverage date: {s}')
    return {'through':s,'ageDays':days,'status':'review' if days>limit else 'within_threshold','thresholdDays':limit}

def backtest(rows):
    # Expanding rolling-origin evaluation: only prior contiguous seasons; no future ratings.
    # Compare last season versus 3-season mean on identical observations.
    groups=defaultdict(dict)
    for school,year,rank in rows: groups[school][year]=rank
    yearly=defaultdict(list)
    for school,years in groups.items():
        for y,actual in sorted(years.items()):
            if all(y-i in years for i in (1,2,3)):
                yearly[y].append((abs(actual-years[y-1]),abs(actual-statistics.mean(years[y-i] for i in (1,2,3)))))
    def summary(items):
        return {'n':len(items),'lastSeasonMAE':round(statistics.mean(x[0] for x in items),3),
                'threeSeasonMAE':round(statistics.mean(x[1] for x in items),3)}
    return {'metric':'FBS SRS rank absolute error (rank places)','method':'Rolling origin, common eligible school-seasons, previous three contiguous seasons only; no coach-specific causal estimate.',
            'overall':summary([x for a in yearly.values() for x in a]) if yearly else None,
            'bySeason':[{'season':y,**summary(items)} for y,items in sorted(yearly.items())]}

def cbb_backtest(schools):
    # Compare prior bid indicator against 3-prior-season bid-rate forecast.
    # 2020 and other unknown years are excluded, never counted as non-bids.
    yearly=defaultdict(list)
    for team in schools:
        history={int(row['year']):row.get('bid') for row in team['history']}
        for year,actual in sorted(history.items()):
            prior=[history.get(year-i) for i in (1,2,3)]
            if actual in (0,1) and all(v in (0,1) for v in prior):
                yearly[year].append(((actual-prior[0])**2,(actual-statistics.mean(prior))**2))
    def summary(items):
        return {'n':len(items),'lastSeasonBrier':round(statistics.mean(x[0] for x in items),5),
                'threeSeasonBrier':round(statistics.mean(x[1] for x in items),5)}
    return {'metric':'NCAA tournament bid Brier score (lower is better)',
            'method':'Retrospective public CBB rankings panel, common eligible school-seasons, prior three consecutive observed seasons only. Fixed panel; selection bias.',
            'overall':summary([x for v in yearly.values() for x in v]) if yearly else None,
            'bySeason':[{'seasonEnd':y,**summary(v)} for y,v in sorted(yearly.items())]}

def build(out,db,today):
    out.mkdir(parents=True,exist_ok=True)
    if db.exists(): raise FileExistsError('choose a new local SQLite output path')
    db.parent.mkdir(parents=True,exist_ok=True)
    con=sqlite3.connect(db)
    try:
        con.executescript((S/'schema.sql').read_text())
        report={'inputs':{},'freshness':{},'warnings':[]}
        for key,rel in INPUTS.items():
            p=A/rel
            if not p.stat().st_size: raise ValueError(f'empty input: {rel}')
            report['inputs'][key]={'path':'assets/'+rel,'sha256':digest(p)}
        finance=[]
        for source in ('eada','ncaa'):
            rows=csvrows(A/INPUTS[source]); counts=Counter()
            for r in rows:
                y=int(r['fiscal_year']); counts[r['data_status']]+=1
                if not r['school'] or not 1900<=y<=today.year: raise ValueError('invalid finance key')
                vals=[num(r.get(k)) for k in ('total_revenue_usd','total_expenditure_usd','football_coaching_compensation_usd')]
                con.execute('INSERT INTO finance VALUES (?,?,?,?,?,?,?,?,?)',(source,r['school'],y,r['data_status'],r.get('source_url') or None,*vals,encode(r)))
                finance.append((source,y,r['data_status']))
            report['inputs'][source].update(rows=len(rows),statuses=dict(counts),missingRevenue=sum(not r['total_revenue_usd'] for r in rows),missingExpenditure=sum(not r['total_expenditure_usd'] for r in rows))
        cbb=json.loads(gzip.decompress(base64.b64decode((A/INPUTS['cbb']).read_bytes())))
        dateval(cbb['asOf'])
        for team in cbb['schools']:
            for r in team['history']:
                con.execute('INSERT INTO cbb_season VALUES (?,?,?)',(team['school'],int(r['year']),encode(r)))
        srs=[(r['school'],int(r['season']),int(r['srs_rank'])) for r in csvrows(A/INPUTS['srs'])]
        con.executemany('INSERT INTO srs_rank VALUES (?,?,?)',srs)
        contracts=csvrows(S/'contracts.csv')
        for r in contracts:
            dateval(r['announced'])
            if not r['source_url'].startswith('https://'): raise ValueError('contract evidence URL required')
            con.execute('INSERT INTO contract_evidence VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',(r['school'],r['sport'],r['coach'],r['announced'],r['source_url'],r['evidence_type'],r['term'] or None,num(r['annual_pay_usd']),num(r['buyout_usd']),r['notes'],num(r['contract_total_usd']),num(r['term_years'])))
        for r in csvrows(A/INPUTS['leads']):
            dateval(r['as_of'])
            for col in ('dec7_probability_pct','feb1_probability_pct'):
                n=num(r[col])
                if n is not None and not 0<=n<=100: raise ValueError('probability outside range')
            con.execute('INSERT INTO coaching_lead VALUES (?,?,?,?)',(r['school'],r['coach'],r['as_of'],encode(r)))
        for r in csvrows(A/INPUTS['sources']):
            con.execute('INSERT INTO source_registry VALUES (?,?)',(r['source_id'],encode(r)))
        for r in csvrows(A/INPUTS['conflicts']):
            con.execute('INSERT INTO compensation_conflict VALUES (?,?,?,?,?)',(r['school'],int(r['fiscal_year']),r['field'],r['comparison_source_id'],encode(r)))
        for key,field,threshold in [('football','asOf',14),('fouls','through',7),('fouls','typesThrough',7),('fouls','crewThrough',7),('fouls','playersThrough',7)]:
            report['freshness'][key+'/'+field]=freshness(json.loads((A/INPUTS[key]).read_text())[field],today,threshold)
        report['freshness']['cbb_rankings']=freshness(cbb['asOf'],today,180)
        report['warnings']=[k+' coverage requires review (may be offseason)' for k,v in report['freshness'].items() if v['status']=='review']
        report['warnings'].append('Compensation conflict records are not resolved; missing is not zero. Coach pool expenditure is not individual salary.')
        report['tables']={t:con.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('finance','cbb_season','srs_rank','contract_evidence','coaching_lead','source_registry','compensation_conflict')}
        report['inputs']['contracts']={'path':'research-platform/contracts.csv','sha256':digest(S/'contracts.csv'),'rows':len(contracts)}
        con.commit()
        if con.execute('PRAGMA integrity_check').fetchone()[0]!='ok': raise ValueError('SQLite integrity failure')
        write(out,'quality.json',report)
        write(out,'finance-coverage.json',[{'source':s,'fiscalYear':y,'status':st,'records':n} for (s,y,st),n in sorted(Counter(finance).items())])
        write(out,'contracts.json',{'coverage':'Pilot; historical announcements are not current executed compensation terms. Null means unverified.', 'records':[dict(r,annual_pay_usd=num(r['annual_pay_usd']),buyout_usd=num(r['buyout_usd']),contract_total_usd=num(r['contract_total_usd']),term_years=num(r['term_years'])) for r in contracts], 'priorResearchLeads':[r for r in csvrows(A/INPUTS['sources']) if r['source_id'].startswith('CONTRACT_P4_')]})
        write(out,'backtest.json',{'football':backtest(srs),'basketball':cbb_backtest(cbb['schools'])})
        write(out,'catalog.json',{'schemaVersion':1,'datasets':{name:digest(out/name) for name in ('quality.json','finance-coverage.json','contracts.json','backtest.json')}})
        print(encode(report['tables']))
    finally: con.close()

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--db',type=Path,required=True)
    p.add_argument('--today',type=date.fromisoformat,default=date.today())
    a=p.parse_args();build(a.out,a.db,a.today)
