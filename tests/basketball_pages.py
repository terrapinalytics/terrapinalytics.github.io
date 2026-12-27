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
      f.onload=()=>setTimeout(async()=>{
        const d=f.contentDocument,q=s=>d.querySelector(s)
        let error=''
        try {
          if(d.documentElement.scrollWidth>width+2) throw Error('overflow '+d.documentElement.scrollWidth)
          if(slug==='cbb-recruiting'){
            if(q('#threshold').value!=='200'||!q('#sample').textContent.includes('4,000 prospects')||!q('canvas#map')||!q('#schoolRows button'))throw Error('map')
            const change=(id,value)=>{
              q(id).value=value
              q(id).dispatchEvent(new f.contentWindow.Event('change',{bubbles:true}))
            }
            change('#school','Maryland')
            const toggle=q('.class-list button')
            if(!toggle||toggle.textContent!=='2026'||q('.class-list thead').textContent.includes('Known'))throw Error('local classes')
            const original=f.contentWindow.fetch
            f.contentWindow.fetch=async()=>({ok:true,json:async()=>Array.from({length:13},(_,i)=>['Recruit '+i,i===0?'Maryland':i<11?'Other':null,12])})
            toggle.click()
            await new Promise(resolve=>setTimeout(resolve,10))
            const local=q('#class-2026')
            if(local.hidden||local.querySelectorAll('.local-pair').length!==14||!local.textContent.includes('Unreported')||!local.textContent.includes('Maryland'))throw Error('local details')
            toggle.click()
            if(!local.hidden)throw Error('local collapse')
            f.contentWindow.fetch=original
            change('#school','')
            change('#threshold','all')
            if(!q('#sample').textContent.includes('11,101 prospects'))throw Error('all classes')
            change('#last','2027')
            if(!q('#sample').textContent.includes('11,423 prospects'))throw Error('2027')
            if(q('#threshold option[value="150"]'))throw Error('unexpected Top 150')
            for(const key of ['five','blue','top50','top100']){
              change('#threshold',key)
              if(!q('#sample').textContent.includes(q('#threshold').selectedOptions[0].textContent))throw Error(key)
            }
            change('#threshold','100')
            if(d.querySelectorAll('#grid tbody tr').length!==79)throw Error('profile table')
            if(width===390){
              q('.mobile-map-filters').click()
              if(q('#map-filter-panel').hidden)throw Error('filter drawer')
            }
            if(q('#dest,#mix,#first option[value="2015"]:not([hidden])')||q('#radius').value!=='50'||q('#bandwidth').value!=='25')throw Error('map controls')
            d.documentElement.classList.add('dashboard-embedded')
            const style=d.createElement('style')
            style.textContent='.dashboard-embedded #mapbox canvas {touch-action:pan-y}'
            d.head.append(style)
            if(f.contentWindow.getComputedStyle(q('#map')).touchAction!=='none')throw Error('map drag')
            change('#radius','100')
            change('#bandwidth','15')
            change('#school','Maryland')
            q('#comparison').open=true
            q('#players').click()
            if(d.querySelectorAll('#grid tbody tr').length!==83)throw Error('Maryland sample')
            if(!q('#sample').textContent.includes('1192 profile schools'))throw Error('college denominator')
            change('#scope','all')
            q('#search').value='Tylis Jordan'
            q('#search').dispatchEvent(new f.contentWindow.Event('input'))
            if(!q('#grid tbody').textContent.includes('Ole Miss'))throw Error('high school signing')
            q('#plus').click()
            q('#commitments-view').click()
            if(q('#commitment-breakdown').hidden||!q('#commitment-bands details'))throw Error('commitments')
            if(!q('#commitment-title').textContent.includes('Maryland commitments'))throw Error('commitment school')
            change('#threshold','200')
            if(!q('#sample').textContent.includes('3,272')||!q('#comparison').hidden)throw Error('rating totals')
            change('#first','2015')
            change('#last','2015')
            if(!q('#sample').textContent.includes('197 reported'))throw Error('2015 commitments')
            q('#locations-view').click()
            change('#threshold','50')
            q('#locations-view').click()
            q('#reset-filters').click()
            if(q('#radius').value!=='50'||q('#bandwidth').value!=='25'||q('#threshold').value!=='200')throw Error('map reset')
            change('#threshold','100')
            q('#states').click()
            if(!q('#grid tbody tr'))throw Error('state table')
          }else{
            q('#scope').value='Forecast'
            q('#scope').dispatchEvent(new f.contentWindow.Event('input',{bubbles:true}))
            if(d.querySelectorAll('#body tr').length!==17||!q('#totals').textContent.includes('4.80'))throw Error('forecasts')
            q('.school').click()
            if(q('#detail').hidden||!q('#info').textContent.includes('Forecast revisions'))throw Error('coach details')
            q('#close').click()
            q('#cp').value='mar14'
            q('#cp').dispatchEvent(new f.contentWindow.Event('input',{bubbles:true}))
            if(!q('#detail').hidden||!q('#body').textContent.includes('57%'))throw Error('checkpoint')
            q('#reset').click()
            if(q('#cp').value!=='apr06')throw Error('carousel reset')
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
