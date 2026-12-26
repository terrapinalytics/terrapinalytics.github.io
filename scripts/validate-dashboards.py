"""Run before rendering. Keep row-level findings out of the Pages artifact."""
import base64,csv,gzip,json,sys
from pathlib import Path

root=Path('assets')
observed={}
def check(ok,msg):
    if not ok and root==Path('assets'):
        raise ValueError(msg)

def read(name):
    data=(root/name).read_bytes()
    if name.endswith('.gz'):
        data=gzip.decompress(data)
    if name.endswith('.txt'):
        data=gzip.decompress(base64.b64decode(data))
    if name.endswith('.js'):
        data=data.split(b'=',1)[1].strip().rstrip(b';')
    return json.loads(data)

def track(label,rows,key,fields):
    table={}
    for row in rows:
        ident=key(row)
        check(ident and ident not in table,label+' duplicate or empty key')
        table[ident]={k for k in fields if row.get(k) not in ('',None)}
    observed[label]=table

def inspect():
    fin=read('finance/data.packed.txt')['records']
    key=lambda x:(x['a'],x['s'],x['y'])
    track('finance',fin,key,['rev','exp','fbexp','aid','fees','tickets','donors'])
    football={(x['a'],x['s'],x['y']):x.get('fbexp') for x in fin}
    for source in ('ncaa','eada','secondary'):
        data=read('finance/sport-detail-'+source+'.packed.txt')
        rows=data['records']
        track(source,rows,key,set().union(*data['catalogs'].values()))
        for x in rows:
            cat=data['catalogs'][x['a']]
            if x['a'].endswith(' · Football'):
                total=x.get('expense' if source=='eada' else 'nTOTAL_EXPENSE')
                same=football.get((source.upper(),x['s'],x['y']))
                check(total is None or same is None or abs(total-same)<=1,'Football totals disagree')
            if source!='ncaa':
                continue
            if 'previously extracted' in x['status'] and not x['a'].endswith(' · Football'):
                check(not x.get('n41A') and not x.get('n41'),'Football-only expense outside football')
            parts=sum(x.get(k,0) for k,v in cat.items() if v['group']=='Expenses' and k!='nTOTAL_EXPENSE')
            check('nTOTAL_EXPENSE' not in x or parts<=x['nTOTAL_EXPENSE']+1,'Check sport expense components against filing')
    recruits=read('recruiting/data.js')
    players=[dict(zip(recruits['fields'],r,strict=True)) for r in recruits['players']]
    track('prospects',players,lambda r:r['player_url'],['commitment_school','city_latitude','city_longitude'])
    for r in players:
        lat,lon=r['city_latitude'],r['city_longitude']
        check((lat is None and lon is None) or (-90<=lat<=90 and -180<=lon<=180),'Invalid coordinates')
    check(sum(r['city_latitude'] is None for r in players)<=30,'New unmapped recruits')
    check(sum(not r['commitment_school'] for r in players)<=243,'Review unassigned commitments')
    fees=read('articles/student-fee-dashboard/data.js')
    track('fees',fees,lambda x:x['school'],['annual_athletics_fee_used_usd','annual_ticket_cost_or_priced_subset_usd'])
    with next((root/'articles/student-fee-dashboard').glob('P4_Student_Annual*.csv')).open(encoding='utf-8-sig') as f:
        export=list(csv.DictReader(f))
    check(len(export)==len(fees) and all(all(r[k]==v for k,v in e.items()) for r,e in zip(fees,export)),'Cost export differs')
    for group,rows in [('football',read('coaching/rankings.json')['programs']),('basketball',read('cbb-rankings/data.packed.txt')['schools'])]:
        track(group,rows,lambda x:x['school'],['conference'])
        observed[group+' ranks']={x['school']:int(x.get('benchmark',x)['rank']) for x in rows}
    evidence=read('coaching/ranking-evidence.json')['schools']
    observed['football inputs']={s:set(v) for s,v in evidence.items()}
    observed['basketball inputs']={x['school']:{k for k,v in x['metrics'].items() if v is not None} for x in rows}
    track('titles',read('championships/data.packed.txt')['records'],lambda x:tuple(x[k] for k in 'yspgt'),['u'])
    track('carousel',read('coaching/odds.json')['rows'],lambda x:(x['as_of'],x['school']),['coach','status'])
    with (root/'finance/escalation/explorer_series.csv').open() as f:
        track('index',list(csv.DictReader(f)),lambda x:(x['series_id'],x['cohort'],x['fiscal_year']),['index'])
    for r in read('football-success/coverage.json')['bySeason']:
        if r['season']>=2014:
            check(not r['missingGames'] and not r['partialGames'],'Incomplete football schedule')
    season=read('fouls/meta.json')['seasons'][-1]
    y=str(season['year'])
    coverage=read('fouls/coverage-'+y+'.json')
    games=read('fouls/games-'+y+'.json.gz')
    players=read('fouls/players-'+y+'.json.gz')
    track('games'+y,games,lambda x:x['id'],['hf','af','p'])
    track('players'+y,players,lambda x:(x['g'],x['t'],x['id']),['p','c','d'])
    ids={g['id']:g for g in games}
    check(set(ids)==set(coverage['finals']) and len(ids)==season['games'],'Schedule mismatch')
    played={r['g'] for r in players}
    for r in players:
        g=ids[r['g']]
        check(r['t'] in (g['h'],g['a']) and r['p']>0 and sum(r['ct'])==r['c'] and sum(r['dt'])==r['d'],'Player mismatch')
    for g in games:
        check(set(coverage['finals'][g['id']]['sides'])=={g['h'],g['a']},'Schedule identity')
        if g['clean']:
            check(any(all(sum(g[i+'t'])-tech*g[i+'t'][5]==g[i+'f'] for i in 'ha') for tech in [0,1]),'Foul reconciliation')
    for label,field,missing in [('crews','crew',{k for k,g in ids.items() if len(g['refs'])!=3}),('foulTypes','clean',{k for k,g in ids.items() if not g['clean']}),('playerPossessions','playerGames',set(ids)-played)]:
        check(set(coverage['deferred'][label])==missing and len(ids)-len(missing)==season[field],label+' metadata mismatch')
        observed['games'+y].update({k:observed['games'+y][k]|{label} for k in ids.keys()-missing})
    return observed.copy()

def compare(old,new):
    for label,records in old.items():
        if label not in new and label.startswith(('players','games')):
            continue
        if label.endswith(' ranks'):
            for school,rank in records.items():
                if abs(new[label][school]-rank)>=15:
                    check(old[label[:-6]+' inputs'][school]==new[label[:-6]+' inputs'][school],'Large rank move with changed inputs')
            continue
        lost=sum(not fields<=new[label].get(k,set()) or k not in new[label] for k,fields in records.items())
        check(not lost,f'{label} has {lost} lost records or fields')

if __name__=='__main__':
    current=inspect()
    if len(sys.argv)>1:
        root=Path(sys.argv[1])
        observed={}
        previous=inspect()
        root=Path('assets')
        compare(previous,current)
    print('Dashboard checks passed')
