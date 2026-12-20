"""Build the public school-level snapshot from the private audited research checkpoints.
Usage: python scripts/build-cbb-program-rankings.py --research /path/to/research/outputs
No raw player records, annual proprietary ratings, or scheduled compensation tables exported.
"""
from pathlib import Path
import argparse,json,math,gzip,base64
import pandas as pd
p=argparse.ArgumentParser();p.add_argument('--research',type=Path,required=True);p.add_argument('--output',type=Path,default=Path('assets/cbb-rankings/data.packed.txt'));args=p.parse_args()
root=args.research
def read(folder,file):return pd.read_csv(root/folder/file)
def num(v,places=8):return round(float(v),places) if pd.notna(v) and math.isfinite(float(v)) else None
def rowfields(row,fields):return {k:num(row[v]) for k,v in fields.items()}
metrics=read('cbb_final_model_audit','metric_percentiles.csv').set_index('school')
rank=read('cbb_final_model_audit','program_ranks_and_uncertainty.csv').set_index('school')
raw=read('cbb_revised_model','revised_program_metrics.csv').set_index('school')
conf=read('cbb_revised_model','revised_ranking_and_sensitivity.csv').set_index('school')
arena=read('cbb_fan_portal','arena_school_model_sensitivity.csv').set_index('school')
panel=read('cbb_model_inputs','school_season_model_panel.csv')
recr=read('cbb_model_inputs','recruiting_transfer_school_class.csv')
geo=read('cbbd_top200','school_class_geography.csv').query('rank_threshold==100').set_index(['school','class_year','radius_miles'])
portal=read('cbb_fan_portal','portal_school_class_diagnostics.csv')
salary=read('cbb_final_model_audit','updated_salary_panel.csv')
capacity=read('cbb_fan_portal','arena_school_season_utilization.csv')
assert len(metrics)==79 and metrics.index.is_unique
weights={'kenpom_25yr':15,'kenpom_10yr':8,'deep_tournament_success':7,'tournament_bid_rate':5,'revenue':15,'roster_budget':10,'historical_attendance':12,'arena_utilization':3,'top100_recruiting':7,'top50_premium':3,'geographic_market':3,'portal':2,'salary':10}
schools=[]
for s,m in metrics.iterrows():
 r=rank.loc[s];v=raw.loc[s];a=arena.loc[s];c=conf.loc[s];rows=[]
 for _,h in panel[panel.school.eq(s)].sort_values('season_end').iterrows():
  y=int(h.season_end)
  entry={'year':y,**rowfields(h,{'bid':'ncaa_bid','sweet16':'ncaa_sweet16','final4':'ncaa_final4','champion':'ncaa_champion','revenue':'eada_mbb_revenue_2025_usd','expense':'eada_mbb_expense_2025_usd','attendance':'ncaa_home_attendance_avg','games':'ncaa_home_games'})}
  entry['revenueSource']=h.eada_source_url if isinstance(h.eada_source_url,str) else None
  entry['attendanceSource']=h.source_url if isinstance(h.source_url,str) and entry['attendance'] is not None else None
  if y==2020:
   for key in ('bid','sweet16','final4','champion'):entry[key]=None
  rows.append(entry)
 classes=[]
 for _,h in recr[recr.school.eq(s)].sort_values('class_year').iterrows():
  y=int(h.class_year)
  q=portal[(portal.school==s)&(portal.class_year==y)]
  entry={'year':y,**rowfields(h,{'top100':'top100_commits','top50':'top50_commits'}),'market100':num(geo.loc[(s,y,100),'competition_adjusted_supply']),'market250':num(geo.loc[(s,y,250),'competition_adjusted_supply'])}
  if not q.empty:
   entry['portalTop100']=num(q.iloc[0].top100);entry['portalRated']=num(q.iloc[0].rating_coverage)
  classes.append(entry)
 salaries=[{'year':int(h.season_end),'percentile':num(h.peer_percentile),'basis':'Actual tax reportable pay' if h.tax_proxy else ('Reported scheduled pay' if 'USA Today' in h.pay_basis else 'Contract evidence'),'source':h.source_url} for _,h in salary[salary.school.eq(s)].sort_values('season_end').iterrows()]
 capacities=[{'year':int(h.season_end),'low':num(h.reported_utilization_low),'high':num(h.reported_utilization_high),'method':h.denominator_method if isinstance(h.denominator_method,str) else None} for _,h in capacity[capacity.school.eq(s)].sort_values('season_end').iterrows()]
 schools.append({'school':s,'conference':c.conference_2025_26,'metrics':{k:num(m[k]) for k in weights},'benchmark':{'rank':int(r.core_rank),'score':num(r.core_score),'weightLow':num(r.weight_perturbation_p5_rank),'weightHigh':num(r.weight_perturbation_p95_rank)},'salaryYears':int(r.salary_years),'arenaRankLow':int(a.util_rank_best_capacity_bounds),'arenaRankHigh':int(a.util_rank_worst_capacity_bounds),'arenaYears':int(a.seasons),'arenaLow':num(a.util_low),'arenaHigh':num(a.util_high),'summary':rowfields(v,{'revenue':'real_revenue_5_usable_year_avg','revenueYears':'real_revenue_year_count','attendance':'attendance_10yr_available_avg','attendanceYears':'attendance_10yr_seasons','bidRate':'bid_rate_25yr','top100':'top100_commits_per_class_15yr','top50':'top50_commits_per_class_15yr','market100':'competition_adjusted_top100_supply_100mi','market250':'competition_adjusted_top100_supply_250mi','portalCoverage':'portal_incoming_rating_coverage_5yr'}),'history':rows,'recruiting':classes,'salaryHistory':salaries,'arenaHistory':capacities})
out={'asOf':'2026-12-19','seasonEnd':2026,'financeEnd':2025,'classEnd':2026,'weights':weights,'schools':schools}
args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_bytes(base64.b64encode(gzip.compress(json.dumps(out,separators=(',',':'),allow_nan=False).encode(),mtime=0)))
print(len(schools),args.output.stat().st_size)
