"""Run in the existing offline Chrome test server."""
import json
import shutil
import subprocess
from html import unescape


def check(folder, server):
    (folder/'basketball.html').write_text('''<!doctype html><body><script>
    const results=[]
    for(const width of [390,1280])for(const slug of ['cbb-recruiting','cbb-carousel']){
      const f=document.createElement('iframe')
      f.width=width;f.height=840
      f.onload=()=>setTimeout(()=>{
        const d=f.contentDocument,q=s=>d.querySelector(s)
        let error=''
        try {
          if(d.documentElement.scrollWidth>width+2) throw Error('overflow '+d.documentElement.scrollWidth)
          if(slug==='cbb-recruiting'){
            if(d.querySelectorAll('#grid tbody tr').length!==79||!q('#map [data-city]'))throw Error('map')
            q('#players').click()
            if(d.querySelectorAll('#grid tbody tr').length!==83)throw Error('Maryland sample')
            q('#zoom').click()
            q('#states').click()
            if(!q('#grid tbody tr'))throw Error('state table')
          }else{
            q('#scope').value='Forecast'
            q('#scope').dispatchEvent(new f.contentWindow.Event('input',{bubbles:true}))
            if(d.querySelectorAll('#body tr').length!==17||!q('#totals').textContent.includes('4.80'))throw Error('forecasts')
            q('.school').click()
            if(!q('dialog[open]')||!q('#info').textContent.includes('Forecast revisions'))throw Error('coach details')
          }
        }catch(e){error=e.message}
        results.push({width,slug,error})
        if(results.length===4)document.body.textContent=JSON.stringify(results)
      },550)
      f.src='/assets/'+slug+'/index.html'
      document.body.append(f)
    }
    </script>''')
    html=subprocess.check_output([shutil.which('google-chrome') or shutil.which('chromium'),
        '--headless','--disable-gpu','--no-first-run','--user-data-dir='+str(folder/'basket-profile'),
        '--virtual-time-budget=12000','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1',
        '--dump-dom',f'http://127.0.0.1:{server.server_port}/basketball.html'],
        timeout=60,stderr=subprocess.DEVNULL,text=True)
    result=unescape(html.split('<body>')[-1].split('</body>')[0])
    print('Basketball page checks',result[:500])
    assert not any(x['error'] for x in json.loads(result)),result[:500]
