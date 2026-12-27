"""Guard the rendered site. Test real Chrome at two widths without contacting production."""
import contextlib,functools,http.server,json,os,re,shutil,subprocess,tempfile,threading
from pathlib import Path
from datetime import date
from html import unescape

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass

def run(site):
    import record_checks
    record_checks.check()
    pages=[site/'index.html',site/'about.html',*(site/'projects').glob('*.html')]
    previews=set()
    for path in pages:
        html=path.read_text()
        if path.name!='index.html' and path.parent.name=='projects':
            assert 'data-slug=' in html and 'application/ld+json' in html,path
            assert 'aria-label="Related dashboards"' in html,path
        assert 'name="description"' in html and 'rel="canonical"' in html,path
        if path.name != "index.html":
            assert 'rel="canonical" href="https://terrapinalytics.github.io/'+path.relative_to(site).as_posix()+'"' in html,path
        image=re.search(r'property="og:image" content="https://terrapinalytics.github.io/([^"]+)"',html)
        assert image and image[1] not in previews,path
        previews.add(image[1])
        png=(site/image[1]).read_bytes()
        assert png[:4]==b'\x89PNG' and 5000<len(png)<600000,path
        for frame in re.findall(r'<iframe[^>]+>',html):
            assert 'title="' in frame,path
        if path.stat().st_size>1000000:print('::warning::Review large HTML',path)
    assert (site/'sitemap.xml').exists()
    for file in (site/'assets/experience').glob('*.js'):
        subprocess.run(['node','--check',file],check=True)
        assert file.stat().st_size<60000
    for name in ['officiating','football-success','football-officiating']:
        html=(site/'projects'/(name+'.html')).read_text()
        for text in re.findall(r'<p[^>]*class="data-coverage"[^>]*>(.*?)</p>',html):
            from datetime import datetime
            for value in re.findall(r'\b[A-Z][a-z]+ \d{1,2}, 20\d\d',text):
                try:day=datetime.strptime(value,'%B %d, %Y').date()
                except ValueError:continue
                if (date.today()-day).days>14 and date.today().month in ([11,12,1,2,3] if name=='officiating' else [9,10,11,12]):
                    print('::warning::Check in-season data coverage',name,value)
    # Check every operating control including catch-all rows. Blanks remain review items.
    import runpy
    api=runpy.run_path('scripts/audit-mfrs.py')
    base=site/'assets/finance/maryland-mfrs.csv'
    rows=list(api['read'](base))+list(api['read'](base.with_name('maryland-mfrs-other-controls.csv')))
    issues=api['audit'](rows,range(2004,2026),api['reference'](base))
    errors=[r for r in issues if r[1]=='error']
    assert not errors,errors[:5]
    assert len(issues)<=37,issues[:5]
    print('Balanced Maryland MFRS controls',len(rows),'values',len(issues),'known blank totals')
    # Browser fixtures stay outside the published site.
    with tempfile.TemporaryDirectory() as tmp,contextlib.ExitStack() as stack:
        folder=Path(tmp)
        (folder/'assets').symlink_to((site/'assets').resolve(),target_is_directory=True)
        (folder/'check.html').write_text('''<!doctype html><body>
        <script>
        const log=[],bad=[];
        for (const w of [390,1280])for(const finance of [true,false]){
          const f=document.createElement("iframe");
          f.width=w;f.height=800;
          f.src=finance?"/assets/finance/dashboard.html?view=trend&school=Maryland":"/assets/cbb-rankings/index.html#tp="+encodeURIComponent(JSON.stringify({tabs:["compare"]}));
          f.onload=()=>{const d=f.contentDocument;
            f.contentWindow.addEventListener("error",e=>bad.push(e.message));
            let attempts=0;
            const poll=setInterval(()=>{
              if(!d.querySelector(finance?"#trend svg":"#compare:not([hidden])")&&attempts++<35)return;
              clearInterval(poll);
              const tool=d.querySelector(".tp-tools");
              if(!tool||(finance?!d.querySelector("#trend svg"):d.querySelector("#app").hidden||d.querySelector("#compare").hidden))bad.push("dashboard state "+w);
              if(d.documentElement.scrollWidth>w+6)bad.push("overflow "+w);
              if(tool){
                const b=Array.from(tool.querySelectorAll("button")).find(b=>b.textContent==="Export graphic");
                if(b)b.click();
                if(finance){
                  const list=d.querySelector(".tp-dialog select");
                  if(list?.options.length){
                    const i=Array.from(list.options).findIndex(o=>o.textContent.includes("School trend"));
                    if(i<0)bad.push("missing finance trend "+w);
                    list.selectedIndex=Math.max(i,0);list.dispatchEvent(new f.contentWindow.Event("change"))}
                }
              }
              setTimeout(()=>{
                const dialog=d.querySelector(".tp-dialog[open]");
                log.push([finance?"finance":"cbb",w,!!dialog,dialog?.querySelector("p")?.textContent,d.documentElement.scrollWidth]);
                if(!dialog||dialog.querySelector("button").disabled)bad.push("preview "+w);
                if(log.length===4)document.body.textContent=JSON.stringify({log,bad});
              },1200);
            },160);
          };
          document.body.append(f);
        }
        </script>''')
        server=stack.enter_context(http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=tmp)))
        threading.Thread(target=server.serve_forever,daemon=True).start()
        stack.callback(server.shutdown)
        html=subprocess.check_output([shutil.which('google-chrome') or shutil.which('chromium'),'--headless',
            '--disable-gpu','--no-first-run','--user-data-dir='+tmp+'/profile','--virtual-time-budget=14000',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1','--dump-dom',
            f'http://127.0.0.1:{server.server_port}/check.html'],timeout=60,stderr=subprocess.DEVNULL,text=True)
        result=unescape(html.split('<body>')[-1].split('</body>')[0])
        print('Dashboard browser results',result[:450])
        assert not json.loads(result)['bad'],result[:450]
        from basketball_pages import check
        check(folder,server)
