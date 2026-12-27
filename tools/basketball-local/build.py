"""From repository root run python tools/basketball-local/build.py /private/players.json /private/output.
Never commit the input or output. Run node tools/basketball-local/check-local.js /private/output/payload.json
before deploying worker.mjs with LOCAL_LIMIT (60 per minute per client) at basketball-local.terrapinalytics.workers.dev.
"""
from pathlib import Path
import json,sys
root=Path('assets/cbb-recruiting')
here=Path(__file__).parent
a=json.loads(Path(sys.argv[1]).read_text())
out=Path(sys.argv[2]).resolve()
if out.is_relative_to(Path.cwd().resolve()):
    raise ValueError('Use a private output directory outside the checkout.')
out.mkdir(exist_ok=True,parents=True)
years=range(2007,2028)
pools={y:sorted([p for p in a if p['year']==y],key=lambda p:(-p['rating'],p['ranking'] or 99999,p['id'])) for y in years}
def dest(p):return (p['committedTo'] or {}).get('name')
def geo(p):
 h=p['hometown'] or {}
 return bool(h.get('latitude') and h.get('longitude'))
schools=json.loads(Path('assets/cbb-recruiting/snapshot.js').read_text()[8:].strip().strip(';'))['schools']
payload={'schools':{s['name']:[s['lat'],s['lon']] for s in schools},'years':{y:[[i,p['stars'],p['name'],dest(p),p['hometown']['latitude'],p['hometown']['longitude']] for i,p in enumerate(pool,1) if geo(p)] for y,pool in pools.items()}}
content=json.dumps(payload,separators=(',',':'))
(out/'payload.json').write_text(content)
(out/'worker.mjs').write_text('const data='+content+';\n'+(here/'query.js').read_text()+'\n'+(here/'worker.mjs').read_text())
