"""Prepare bounded, idempotent D1 SQL batches from an already validated local warehouse.
Does not connect to Cloudflare or execute remote queries.
"""
import argparse, json, sqlite3
from pathlib import Path
TABLES=('finance','cbb_season','srs_rank','contract_evidence','coaching_lead','source_registry','compensation_conflict')
SCHEMA=Path(__file__).resolve().parents[1]/'research-platform/schema.sql'

def export(db,out,batch=250,max_rows=15000):
    if not 1<=batch<=500 or not 1<=max_rows<=20000: raise ValueError('batch/row cap exceeded')
    con=sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        counts={t:con.execute('SELECT COUNT(*) FROM '+t).fetchone()[0] for t in TABLES}
        if sum(counts.values())>max_rows: raise ValueError('warehouse exceeds export row cap; design an incremental import')
        out.mkdir(parents=True,exist_ok=False)
        (out/'000-schema.sql').write_text(SCHEMA.read_text())
        files=[]
        for table in TABLES:
            info=con.execute('PRAGMA table_info('+table+')').fetchall()
            cols=[r[1] for r in info]
            keys=[r[1] for r in sorted((r for r in info if r[5]),key=lambda r:r[5])]
            fields=[c for c in cols if c not in keys]
            rows=con.execute('SELECT '+','.join('quote('+c+')' for c in cols)+' FROM '+table+' ORDER BY '+','.join(keys))
            action=('DO UPDATE SET '+','.join(c+'=excluded.'+c for c in fields)+' WHERE '+' OR '.join(table+'.'+c+' IS NOT excluded.'+c for c in fields)) if fields else 'DO NOTHING'
            template='INSERT INTO '+table+' ('+','.join(cols)+') VALUES ({}) ON CONFLICT ('+','.join(keys)+') '+action+';\n'
            while chunk:=rows.fetchmany(batch):
                name=f'{len(files)+1:03d}-{table}.sql'
                (out/name).write_text(''.join(template.format(','.join(row)) for row in chunk))
                files.append({'file':name,'rows':len(chunk)})
        (out/'manifest.json').write_text(json.dumps({'counts':counts,'batches':files,'totalRows':sum(counts.values()),'warning':'Rows are not billed writes; index updates may add writes. Check actual account usage first.'},indent=2)+'\n')
    finally: con.close()

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('db',type=Path);p.add_argument('out',type=Path);p.add_argument('--batch',type=int,default=250);p.add_argument('--max-rows',type=int,default=15000);a=p.parse_args();export(a.db,a.out,a.batch,a.max_rows)
