/* Shared behavior for published dashboards. Keep the source tools independently usable. */
(() => {
  'use strict';
  const {slug,mode,title}=document.currentScript.dataset;
  const one=(s,root=document)=>root.querySelector(s);
  const all=(s,root=document)=>[...root.querySelectorAll(s)];
  const visible=e=>e && !!e.getClientRects().length && getComputedStyle(e).visibility!=='hidden';
  const overview='/projects/'+slug+'.html';
  const embedded=window.top!==window;
  const container=mode==='live'?one('.maryland-live'):document.body;
  const events=['dashboard_view','filter_change','school_select','comparison_created','chart_export','share_link','data_download','methodology_open','dashboard_error'];
  function track(name){
    if(!events.includes(name))return;
    if(embedded){
      parent.postMessage({type:'tp-action',slug,name},location.origin);
      return;
    }
    if(location.hostname!=='terrapinalytics.github.io')return;
    window.dataLayer??=[];
    function tag(){window.dataLayer.push(arguments)}
    tag('event',name,{send_to:'G-SM6D7QFFD7',dashboard:slug,dashboard_path:overview,
      display_mode:mode==='tool'?'standalone':'project'});
  }
  if(!embedded)track('dashboard_view');
  let errorSent=false;
  function report(){if(!errorSent){errorSent=true;track('dashboard_error')}}
  window.addEventListener('error',report);
  window.addEventListener('unhandledrejection',report);
  document.addEventListener('click',event=>{
    const el=event.target.closest('a,button,summary');
    if(!el)return;
    if(el.matches('a[download],a[href*=".csv"],#download,#export,#export-view'))track('data_download');
    if(el.matches('summary') && !el.parentElement.open && /method|source|coverage|how |definitions/i.test(el.textContent))track('methodology_open');
    if(!el.closest('.tp-tools') && (el.matches('#share')||/copy view link/i.test(el.textContent)))track('share_link');
    if(el.matches('[data-school]'))track('school_select');
    if(el.matches('button')&&/compare schools/i.test(el.textContent))track('comparison_created');
  },true);
  if(mode==='host'){
    addEventListener('message',e=>{
      if(e.origin===location.origin && e.data?.type==='tp-action' && e.data.slug===slug &&
          all('iframe').some(f=>f.contentWindow===e.source))track(e.data.name);
    });
    return;
  }
  if(!container)return;
  const create=(tag,cls,text)=>{
    const el=document.createElement(tag);el.className=cls;
    if(text)el.textContent=text;
    return el;
  };
  function action(text,fn){
    const b=create('button','tp-button',text);b.type='button';b.addEventListener('click',fn);return b;
  }
  const bar=create('div','tp-tools');
  bar.setAttribute('role','group');bar.setAttribute('aria-label','Dashboard actions');
  container.prepend(bar);
  if(!embedded && mode==='tool'){
    const nav=create('nav','tp-nav');nav.setAttribute('aria-label','Terrapinalytics');
    for(const [label,path] of [['Terrapinalytics','/'],['Overview & sources',overview],['All dashboards','/projects/']]){
      const a=create('a','',label);a.href=path;nav.append(a);
    }
    bar.before(nav);
  }
  const stateFields='select[id],input[id][type=checkbox],input#search,select[data-compare],input[data-metric],input[data-weight]';
  const switchers='button[data-view],button[data-half],#teams button[data-id],button[id$="-view"]';
  const key=e=>e.id||['compare','metric','weight'].map(k=>e.hasAttribute('data-'+k)?k+':'+e.dataset[k]:'').join('');
  const value=e=>e.type==='checkbox'?+e.checked:e.value;
  const allowed=e=>!e.closest('.tp-tools,.tp-dialog,form') && !e.disabled;
  const fields=()=>all(stateFields,container).filter(allowed);
  function compareOrder(state){
    const slots=all('select[data-compare]',container);
    const desired=slots.map(el=>state[key(el)]);
    if(!slots.length||desired.some((v,i)=>![...slots[i].options].some(o=>o.value===v)))return;
    const chosen=desired.filter(Boolean);
    if(new Set(chosen).size!==chosen.length)return;
    const set=(el,v)=>{el.value=v;el.dispatchEvent(new Event('change',{bubbles:true}))};
    for(const [i,el] of slots.entries()){
      const wanted=desired[i];
      if(el.value===wanted)continue;
      const occupied=wanted&&slots.find(x=>x.value===wanted);
      if(occupied){
        const free=[...occupied.options].find(o=>o.value&&!desired.includes(o.value)&&!slots.some(x=>x.value===o.value));
        if(!free)return;
        set(occupied,free.value);
      }
      set(el,wanted);
    }
  }
  const flash=create('span','tp-message');flash.setAttribute('role','status');
  let timer;
  function say(msg){clearTimeout(timer);flash.textContent=msg;timer=setTimeout(()=>flash.textContent='',4500)}
  const nativeShare=one('#share',container)||all('button',container).find(b=>/copy view link/i.test(b.textContent));
  const custom=['football-officiating','student-athletics-costs','cbb-program-rankings','maryland-basketball-live'].includes(slug);
  async function share(){
    if(nativeShare){nativeShare.click();return}
    const url=new URL(location.href);
    const state=Object.fromEntries(fields().map(e=>[key(e),value(e)]));
    state.tabs=all(switchers,container).filter(e=>e.getAttribute('aria-pressed')==='true').map(e=>e.id||e.dataset.view||(e.dataset.id?'team:'+e.dataset.id:'half:'+e.dataset.half));
    url.hash='tp='+encodeURIComponent(JSON.stringify(state));
    track('share_link');
    try{await navigator.clipboard.writeText(url.href);say('View link copied')}
    catch{window.prompt('Copy view link',url.href)}
  }
  if(custom || slug==='recruiting'){
    bar.append(action('Copy view link',share));
  }
  let restoring=false;
  async function restore(){
    if(!custom||!location.hash.startsWith('#tp=')||location.hash.length>10000)return;
    let state;
    try{state=JSON.parse(decodeURIComponent(location.hash.slice(4)))}catch{return}
    if(!state||typeof state!=='object'||!Array.isArray(state.tabs))return;
    restoring=true;
    const wait=()=>new Promise(resolve=>setTimeout(resolve,180));
    try{
      for(let i=0;i<65;i++){
        if(slug==='cbb-program-rankings'?visible(one('#app')):
            slug==='football-officiating'?one('#team')?.options.length>1:
            mode==='live'?one('#recent-game')?.options.length:fields().some(e=>e.options?.length>1))break;
        await wait();
      }
      if(mode==='live'){
        const game=one('#recent-game');
        for(let i=0;game?.disabled && i<70;i++)await wait();
        if(game && game.value!==state['recent-game'] &&
            [...game.options].some(o=>o.value===state['recent-game'])){
          game.value=state['recent-game'];
          game.dispatchEvent(new Event('change',{bubbles:true}));
          await wait();
          for(let i=0;game.disabled && i<70;i++)await wait();
        }
      }
      for(const e of all(switchers,container)){
        if(state.tabs.includes(e.id||e.dataset.view||(e.dataset.id?'team:'+e.dataset.id:'half:'+e.dataset.half))&&e.getAttribute('aria-pressed')==='false')e.click();
      }
      if(slug==='cbb-program-rankings')compareOrder(state);
      const priority=['conference','season','through','salary','recent-game'];
      const keys=fields().map(key).sort((a,b)=>(priority.indexOf(a)+1||100)-(priority.indexOf(b)+1||100));
      for(const k of keys){
        const e=fields().find(x=>key(x)===k),v=state[k];
        if(k.startsWith('compare:')||!e||!Object.hasOwn(state,k)||v===value(e))continue;
        if(e.type==='checkbox'){if(v!==0&&v!==1)continue;e.checked=!!v}
        else{
          if(typeof v!=='string'||v.length>150)continue;
          if(e.options&&![...e.options].some(o=>o.value===v))continue;
          if(e.type==='number'&&(!v||!Number.isFinite(+v)||+v<0||+v>100))continue;
          e.value=v;
        }
        e.dispatchEvent(new Event(e.type==='search'?'input':'change',{bubbles:true}));
        if(priority.includes(k))await wait();
        if(slug==='football-officiating' && priority.includes(k)){
          for(let i=0;i<70 && one('#comparison')?.hidden;i++)await wait();
        }
      }
      if(fields().some(e=>Object.hasOwn(state,key(e)) && state[key(e)]!==value(e)))say('Some saved filters are unavailable.');
    }finally{restoring=false}
  }
  container.addEventListener('change',e=>{
    if(restoring||!e.target.matches(stateFields)||!allowed(e.target))return;
    const id=key(e.target);
    track(/compare|comparison/.test(id)?'comparison_created':/team|school/.test(id)?'school_select':'filter_change');
  });
  if(custom && !one('#reset-filters',container))bar.append(action('Reset view',()=>{
    const u=new URL(location.href);u.hash='';u.search='';location.replace(u);if(u.href===location.href)location.reload();
  }));
  restore().catch(report);
  // Expose existing hover explanations on touch screens.
  container.addEventListener('click',e=>{
    const hint=e.target.closest('abbr[title],th[title],.factor-stat-value[title],.rate-value[title]');
    if(!hint||hint.closest('button,a')||!phone.matches)return;
    const info=create('dialog','tp-dialog');
    info.setAttribute('aria-label','Metric details');
    info.append(create('p','',hint.title),action('Close',()=>info.close()));
    info.onclose=()=>info.remove();document.body.append(info);info.showModal();
    if(embedded&&window.frameElement){
      info.style.margin='0 auto';
      info.style.top=Math.max(0,Math.min(window.innerHeight-info.offsetHeight,parent.innerHeight/2-window.frameElement.getBoundingClientRect().top-info.offsetHeight/2))+'px';
    }
  });
  // Mobile controls leave the original table intact for sorting, search and downloads.
  const phone=matchMedia('(max-width:700px)');
  const tables=new Map(), panels=new Map();
  function mobile(){
    for(const [t,b] of tables)if(!t.isConnected){b.remove();tables.delete(t)}
    for(const [el,b] of panels)if(!el.isConnected){b.remove();panels.delete(el)}
    for(const el of all('.dashboard-filter-grid,.dashboard-fields,.chart-controls',container)){
      if(el.closest('details,#map-filter-panel')||el.querySelectorAll('select,input').length<3)continue;
      let btn=panels.get(el);
      if(!btn){
        if(!visible(el))continue;
        btn=action('Filters',()=>{el.classList.toggle('tp-fold');mobile()});
        btn.classList.add('tp-fold-button');el.before(btn);panels.set(el,btn);
      }
      btn.hidden=!phone.matches||el.hidden||!!el.closest('[hidden]');
      btn.setAttribute('aria-expanded',String(!el.classList.contains('tp-fold')));
      const count=all('select,input',el).filter(x=>!x.disabled).length;
      const label=(el.classList.contains('tp-fold')?'Show':'Hide')+' filters ('+count+')';
      if(btn.textContent!==label)btn.textContent=label;
    }
    for(const t of all('table',container)){
      if(!visible(t)||!t.tBodies.length)continue;
      const rows=[...t.tBodies[0].rows],n=rows.length;
      const actual=rows.filter(r=>!r.hidden&&!r.matches('.detail,.subrow,[aria-hidden=true]'));
      const focus=one('#school,#team,#evidence-school',container)?.selectedOptions?.[0]?.textContent.trim();
      const name=focus||'Maryland';
      const index=[...(t.tHead?.rows[0]?.cells||[])].findIndex(c=>/^(school|team|program)\b/i.test(c.textContent.trim()));
      for(const r of actual){
        r.classList.toggle('tp-highlight',index>=0&&r.cells[index]?.textContent.trim()===name);
      }
      if(n<16||actual.length!==n||t.tBodies.length!==1||t.querySelector('tbody [rowspan],tbody [colspan],tbody tr[aria-expanded]')){
        t.classList.remove('tp-short');if(tables.has(t))tables.get(t).hidden=true;continue;
      }
      let b=tables.get(t);
      if(!b){
        b=action('',()=>{t.toggleAttribute('data-tp-all');mobile()});
        b.classList.add('tp-expand');
        const box=t.closest('.tablebox,.tablewrap,.table-wrap,.scroll,.ranking')||t;
        box.after(b);tables.set(t,b);
      }
      const expanded=t.hasAttribute('data-tp-all');
      b.hidden=!phone.matches;
      const selected=actual.findIndex(r=>r.classList.contains('tp-highlight'));
      const label=expanded?'Show first 15 rows':'Show all '+n+' rows'+(selected>=15?' · '+name+' at row '+(selected+1):'');
      if(b.textContent!==label)b.textContent=label;
      b.setAttribute('aria-expanded',String(expanded));
      t.classList.toggle('tp-short',phone.matches&&!expanded);
    }
  }
  let frame;
  function schedule(){cancelAnimationFrame(frame);frame=requestAnimationFrame(mobile)}
  new MutationObserver(schedule).observe(container,{childList:true,subtree:true});
  phone.addEventListener('change',schedule);
  container.addEventListener('click',schedule);container.addEventListener('change',schedule);schedule();

  function download(blob,ext){
    const link=create('a','');link.href=URL.createObjectURL(blob);link.download=slug+'.'+ext;
    link.click();setTimeout(()=>URL.revokeObjectURL(link.href),10000);
  }
  const dialog=create('dialog','tp-dialog');
  dialog.setAttribute('aria-label','Export dashboard');
  const chooser=create('select',''),shape=create('select','');
  chooser.setAttribute('aria-label','Chart or table');shape.setAttribute('aria-label','Image format');
  for(const [name,size] of [['Landscape · 1200 × 675','1200x675'],['Square · 1080 × 1080','1080x1080'],['Portrait · 1080 × 1350','1080x1350']])shape.add(new Option(name,size));
  const preview=create('canvas',''),note=create('p','');
  note.setAttribute('role','status');
  const save=action('Save PNG',()=>preview.toBlob(blob=>{if(blob){download(blob,'png');track('chart_export')}}));
  let targets=[],token=0;
  const csv=action('Table CSV',()=>{
    const table=targets[chooser.selectedIndex];
    const quote=v=>'"'+(/^[=+@-]/.test(v)&&!/^[-+][\d,.]+%?$/.test(v)?"'":"")+v.replaceAll('"','""')+'"';
    const rows=[...table.rows].filter(r=>!r.hidden).map(r=>[...r.cells].map(c=>quote(c.textContent.trim())).join(','));
    download(new Blob([rows.join('\r\n')],{type:'text/csv;charset=utf-8'}),'csv');track('data_download');
  });
  const close=action('Close',()=>dialog.close());
  dialog.append(create('strong','','Export a graphic'),chooser,shape,preview,note,save,csv,close);
  document.body.append(dialog);
  const clean=s=>(s||'').replace(/\s+/g,' ').trim();
  function label(el){
    if(el.closest('#trend'))return 'School trend';
    const parent=el.closest('section,article,.panel,.card,details');
    return clean(el.getAttribute('aria-label')||one('caption',el)?.textContent||
      (parent&&one('h2,h3,summary',parent)?.textContent)||el.id?.replace(/[-_]/g,' ')||title).slice(0,85);
  }
  async function bitmap(el){
    if(el.tagName==='CANVAS')return el;
    const width=Math.max(el.scrollWidth,el.offsetWidth||0,Math.ceil(el.getBoundingClientRect().width));
    const height=Math.min(1800,Math.ceil(el.getBoundingClientRect().height));
    const clone=el.cloneNode(true);
    const originals=[el,...all('*',el)],copies=[clone,...all('*',clone)];
    for(let i=0;i<originals.length;i++){
      const src=originals[i],dest=copies[i];
      if(!dest.style)continue;
      if(src!==el && src.getBoundingClientRect().top-el.getBoundingClientRect().top>height){
        dest.style.display='none';continue;
      }
      const style=getComputedStyle(src);
      for(let j=0;j<style.length;j++){
        const prop=style[j];
        const v=style.getPropertyValue(prop);
        if(!v.includes('url(')&&!prop.startsWith('-webkit'))dest.style.setProperty(prop,v);
      }
      if(src.tagName==='IMG'){
        dest.removeAttribute('srcset');dest.removeAttribute('src');
        if(src.naturalWidth&&new URL(src.src,location.href).origin===location.origin){
          const icon=create('canvas','');icon.width=icon.height=80;
          icon.getContext('2d').drawImage(src,0,0,80,80);dest.src=icon.toDataURL();
        }
      }
      if(src.tagName==='CANVAS'){
        const pic=create('img','');pic.src=src.toDataURL();pic.style.cssText=dest.style.cssText;dest.replaceWith(pic);
      }
      if(style.position==='sticky')dest.style.position='static';
    }
    all('script,iframe,style,link,source,video,object',clone).forEach(e=>e.remove());
    clone.style.margin='0';clone.style.transform='none';
    const data=new XMLSerializer().serializeToString(clone);
    const svg='<svg xmlns="http://www.w3.org/2000/svg" width="'+width+'" height="'+height+'"><foreignObject width="100%" height="100%"><div xmlns="http://www.w3.org/1999/xhtml">'+data+'</div></foreignObject></svg>';
    const img=new Image();img.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(svg);
    await img.decode();return img;
  }
  async function draw(){
    const turn=++token,el=targets[chooser.selectedIndex];if(!el)return;
    csv.hidden=el.tagName!=='TABLE';save.disabled=true;note.textContent='Preparing preview…';
    const [w,h]=shape.value.split('x').map(Number);
    preview.width=w;preview.height=h;
    const ctx=preview.getContext('2d');
    ctx.fillStyle='#fff';ctx.fillRect(0,0,w,h);
    ctx.fillStyle='#141c25';ctx.fillRect(0,0,w,134);
    ctx.fillStyle='#d71942';ctx.fillRect(0,0,13,134);
    ctx.fillStyle='#ffd366';ctx.font='bold 22px system-ui';ctx.fillText(title,42,39,w-80);
    ctx.fillStyle='white';ctx.font='bold 35px system-ui';ctx.fillText((el.closest('#trend')?one('#school')?.value+' · ':'')+label(el),42,83,w-80);
    const settings=fields().filter(e=>e.selectedOptions?.length && !e.closest('[hidden]') && (visible(e)||e.closest('.tp-fold'))).map(e=>e.selectedOptions[0].textContent.trim()).filter(Boolean);
    ctx.font='20px system-ui';ctx.fillText([...new Set(settings)].slice(0,6).join('  ·  '),42,117,w-82);
    try{
      const img=await bitmap(el);if(turn!==token)return;
      const iw=img.naturalWidth||img.width,ih=img.naturalHeight||img.height;
      const scale=Math.min((w-72)/iw,Math.max((h-216)/ih,el.matches('table,#bars,.bars,.chart-bars')?1:0));
      const shown=Math.min(ih,(h-216)/scale);
      ctx.drawImage(img,0,0,iw,shown,(w-iw*scale)/2,154+(h-216-shown*scale)/2,iw*scale,shown*scale);
      if(el.closest('#trend') && one('#legend')){
        let left=37;
        ctx.font='bold 16px system-ui';
        for(const entry of all('#legend span')){
          const icon=one('i',entry);
          ctx.fillStyle=icon?getComputedStyle(icon).borderTopColor:'#141c25';
          ctx.fillRect(left,h-59,17,4);ctx.fillStyle='#141c25';
          ctx.fillText(entry.textContent,left+23,h-51,190);
          left+=Math.min(ctx.measureText(entry.textContent).width,190)+48;
        }
      }
      const partial=shown<ih-1||el.scrollHeight>1800||el.classList.contains('tp-short');
      ctx.fillStyle='#141c25';ctx.font='bold 22px system-ui';ctx.fillText('Terrapinalytics',36,h-23);
      ctx.font='18px system-ui';ctx.textAlign='right';ctx.fillText((partial?'Excerpt   ·   ':'')+location.host+overview,w-36,h-23,w-280);
      ctx.getImageData(0,0,1,1);
      note.textContent=partial?'Preview shows the first rows. Expand the table or choose portrait for more.':'Check the preview before saving.';
      save.disabled=false;
    }catch{if(turn===token)note.textContent='Image unavailable for this selection. Try another chart or table.'}
  }
  chooser.onchange=shape.onchange=draw;
  bar.append(action('Export graphic',()=>{
    targets=all('table,canvas,svg,#bars,#sportbars,#chart-bars,#rate-chart,#score-trend,#ref-stats,#team-foul-comparison,.chart-bars,.bars,.game-score,#factors,.factors,.summary,.plot,.chart,.metric-grid,.cards,.stats,.kpis,.chart-wrap',container)
      .filter(el=>visible(el)&&!el.closest('.tp-dialog,button,nav,thead,td,th')&&el.getBoundingClientRect().width>175&&el.getBoundingClientRect().height>45)
      .filter(el=>!el.matches('.plot,.chart,.chart-wrap')||!one('canvas,svg',el));
    if(!targets.length){say('Open a chart or table to export.');return}
    chooser.replaceChildren(...targets.map((el,i)=>new Option((i+1)+' · '+label(el)+(el.matches('table')?' (table)':''),i)));
    if(embedded && window.frameElement){
      const box=window.frameElement.getBoundingClientRect();
      const h=Math.min(parent.innerHeight,box.height);
      dialog.style.margin='0 auto';
      dialog.style.top=Math.max(0,Math.min(box.height-h,Math.max(0,-box.top)))+h*.04+'px';
      dialog.style.maxHeight=h*.92+'px';
      dialog.style.setProperty('--tp-image',Math.max(90,h*.92-248)+'px');
    }
    dialog.showModal();draw();
  }),flash);
})();
