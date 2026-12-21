"""Compute an independent score-margin strength estimate, NOT historical Sports Reference SRS."""
import argparse
import csv
import hashlib
import io
import json
import math
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from urllib.request import urlopen

URL='https://github.com/sportsdataverse/sportsdataverse-data/releases/download/espn_cfb_schedules/cfb_schedule_{year}.csv'
REQUIRED={'game_id','home_id','away_id','home_score','away_score','status','season_type','neutral_site'}
MODEL='schedule-margin-ridge-v1'


def parse(raw):
    r=csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
    if not REQUIRED <= set(r.fieldnames or []):
        raise ValueError(f'Schedule schema missing {REQUIRED-set(r.fieldnames or [])}')
    games={}
    for row in r:
        if row['status']!='STATUS_FINAL' or row['season_type'] not in ('2','3'):
            continue
        h,a=row['home_id'],row['away_id']
        hs,aw=int(row['home_score']),int(row['away_score'])
        if not h or not a or h==a or min(hs,aw)<0 or not row['game_id']:
            raise ValueError('Invalid completed game')
        g=(h,a,hs-aw)
        if row['game_id'] in games and games[row['game_id']]!=g:
            raise ValueError('Conflicting duplicate game')
        games[row['game_id']]=g
    return list(games.values())


def estimate(games):
    # Ridge on team rating, one point of penalty per unit squared rating.
    # All observed opponents included, even sparse opponents; do not claim
    # official FBS membership, FCS coverage, home advantage or SRS parity.
    adj=defaultdict(list)
    for h,a,m in games:
        adj[h].append((a,m));adj[a].append((h,-m))
    if not adj:
        raise ValueError('No finals')
    r={t:0. for t in adj}
    for _ in range(2000):
        nxt={t:sum(r[o]+m for o,m in v)/(len(v)+1) for t,v in adj.items()}
        if max(abs(nxt[t]-r[t]) for t in r)<1e-9:
            r=nxt;break
        r=nxt
    else:
        raise ValueError('Rating fit failed to converge')
    eligible=sorted((t for t in r if len(adj[t])>=8),key=lambda t:(-r[t],t))
    if len(eligible)<2:
        raise ValueError('No comparable teams')
    return [dict(team_id=t,games=len(adj[t]),rating=round(r[t],6),rank=i) for i,t in enumerate(eligible,1)]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--start',type=int,default=2016)
    p.add_argument('--end',type=int,default=date.today().year-1)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--input-dir',type=Path,help='Offline CSV directory, cfb_schedule_YEAR.csv')
    a=p.parse_args()
    if not 2004<=a.start<=a.end<=date.today().year-1 or a.end-a.start>25:
        p.error('Choose at most 26 completed calendar-year football seasons')
    meta=[]; rows=[]
    for y in range(a.start,a.end+1):
        url=URL.format(year=y)
        if a.input_dir:
            raw=(a.input_dir/f'cfb_schedule_{y}.csv').read_bytes()
        else:
            with urlopen(url,timeout=45) as f: raw=f.read(2_000_001)
        if len(raw)>2_000_000:
            raise ValueError('Schedule exceeds input cap')
        games=parse(raw)
        ratings=estimate(games)
        # Coverage gate, not a complete FBS census: pandemic has fewer games.
        minimum_teams = 70 if y == 2020 else 90
        if len(games)<400 or len(ratings)<minimum_teams:
            raise ValueError(f'Insufficient schedule coverage in {y}: {len(games)}, {len(ratings)}')
        rows.extend(dict(season=y,**r) for r in ratings)
        meta.append(dict(season=y,source=url,sha256=hashlib.sha256(raw).hexdigest(),
                         finals=len(games),eligible_teams=len(ratings),observed_teams=len({t for h,a,m in games for t in (h,a)}),
                         pandemic_coverage_exception=(y==2020)))
        print(y,len(games),len(ratings))
    # Common-observation walk-forward next-season rating backtest; no leakage.
    ix={(r['team_id'],r['season']):r['rating'] for r in rows}
    residual=[]
    for r in rows:
        t,y=r['team_id'],r['season']
        if 2020 not in range(y-3,y+1) and all((t,y-i) in ix for i in (1,2,3)):
            one=ix[t,y-1]; three=sum(ix[t,y-i] for i in (1,2,3))/3
            residual.append((abs(r['rating']-one),abs(r['rating']-three)))
    a.out.mkdir(parents=True,exist_ok=True)
    with (a.out/'football-schedule-ratings.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['season','team_id','games','rating','rank']);w.writeheader();w.writerows(rows)
    summary=dict(model=MODEL,method='Final regular and postseason score margins; ridge penalty 1; no home-field adjustment; eligible teams have >=8 observed games; rank among eligible teams only; 2020 has a reduced coverage gate due to pandemic schedule and is excluded from validation targets and predictors. Not Sports Reference SRS and not a replacement for it.',
                 sources=meta,rows=len(rows),validation=dict(n=len(residual),prior_season_mae=sum(x[0] for x in residual)/len(residual) if residual else None,prior_three_mae=sum(x[1] for x in residual)/len(residual) if residual else None))
    (a.out/'football-ratings-manifest.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary['validation']))

if __name__=='__main__':
    main()
