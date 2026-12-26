"""Guard the rendered site. Test real Chrome at two widths without contacting production."""
import contextlib,functools,http.server,json,os,re,shutil,subprocess,tempfile,threading
from pathlib import Path
from datetime import date
from html import unescape

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass

def run(site):
    pages=[site/'index.html',site/'about.html',*(site/'projects').glob('*.html')]
    previews=set()
    for path in pages:
        html=path.read_text()
        if path.name!='index.html' and path.parent.name=='projects':
            assert 'data-slug=' in html and 'application/ld+json' in html,path
            assert 'aria-label="Related dashboards"' in html,path
        assert 'name="description"' in html and 'rel="canonical"' in html,path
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
    # Browser fixtures stay outside the published site.
    with tempfile.TemporaryDirectory() as tmp,contextlib.ExitStack() as stack:
        folder=Path(tmp)
        (folder/'assets').symlink_to((site/'assets').resolve(),target_is_directory=True)
        (folder/'check.html').write_text('''<!doctype html><body>
        <script>
        const log=[],bad=[];
        for (const w of [390,1280]){
          const f=document.createElement("iframe");
          f.width=w;f.height=800;
          f.src="/assets/cbb-rankings/index.html#tp="+encodeURIComponent(JSON.stringify({tabs:["compare"]}));
          f.onload=()=>{const d=f.contentDocument;
            f.contentWindow.addEventListener("error",e=>bad.push(e.message));
            let attempts=0;
            const poll=setInterval(()=>{
              if(!d.querySelector("#compare:not([hidden])")&&attempts++<35)return;
              clearInterval(poll);
              const tool=d.querySelector(".tp-tools");
              if(!tool||d.querySelector("#app").hidden||d.querySelector("#compare").hidden)bad.push("ranking state "+w);
              if(d.documentElement.scrollWidth>w+6)bad.push("overflow "+w);
              if(tool){
                const b=Array.from(tool.querySelectorAll("button")).find(b=>b.textContent==="Export graphic");
                if(b)b.click();
              }
              setTimeout(()=>{
                const dialog=d.querySelector(".tp-dialog[open]");
                log.push([w,!!dialog,dialog?.querySelector("p")?.textContent,d.documentElement.scrollWidth]);
                if(!dialog||dialog.querySelector("button").disabled)bad.push("preview "+w);
                if(log.length===2)document.body.textContent=JSON.stringify({log,bad});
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
