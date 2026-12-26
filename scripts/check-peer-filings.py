"""Run the summary checks against an archived NCAA long-format extraction."""
import csv,runpy,sys,collections
from pathlib import Path
api=runpy.run_path(str(Path(__file__).with_name('audit-mfrs.py')))
schema=api['reference'](api['ROOT']/'maryland-mfrs.csv')
groups=collections.defaultdict(list)
for r in api['read'](sys.argv[1]):
 if r['granularity']!='Program summary' or r['school']=='Maryland':continue
 y=int(r['fiscal_year'])
 k=api['normalize'](y,r['category_id'])
 if not k:continue
 s=r['sport'].replace("'","’")
 if s=='Other sports':s=api['OTHER']
 groups[r['school'],y].append(dict(fy=y,scope=s,metric=k,source_label=r['category_label'],usd=r['amount_usd'],pdf_page=r['page'],basis=r['amount_status'],measure=r['measure']))
if len(sys.argv)>4:
 for r in api['read'](sys.argv[4]):groups[r['school'],int(r['fy'])].append(r)
with open(sys.argv[2],'w') as f,open(sys.argv[3],'w') as report:
 w=csv.writer(f);w.writerow(['school','fy','severity','check','scope','metric','difference_usd'])
 t=csv.writer(report);t.writerow(['school','fy','values','errors','review','coverage'])
 for (s,y),rows in sorted(groups.items()):
  issues=api['audit'](rows,[y],schema,True)
  for issue in issues:w.writerow((s,*issue))
  t.writerow([s,y,len(rows),sum(i[1]=='error' for i in issues),sum(i[1]=='review' for i in issues),'/'.join(sorted({r['measure'] for r in rows}))])
