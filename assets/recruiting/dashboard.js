/* No remote scripts, tiles, keys or analytics. */
(()=>{'use strict';
const data=window.RECRUIT_DATA,$=id=>document.getElementById(id),canvas=$('map'),ctx=canvas.getContext('2d'),R=3958.7613,rad=Math.PI/180;
const colors={'Maryland':'#E03A3E','NC State':'#CC0000','Penn State':'#041E42','North Carolina':'#4B9CD3','Duke':'#003087','Wake Forest':'#806528','Baylor':'#154734','Virginia':'#232D4B','Virginia Tech':'#630031','West Virginia':'#002855','Rutgers':'#CC0033','Pittsburgh':'#003594','Ohio State':'#BB0000','Michigan':'#00274C','Alabama':'#9E1B32','Georgia':'#BA0C2F','Texas':'#BF5700','USC':'#990000','UCLA':'#2774AE','Notre Dame':'#0C2340','Oregon':'#154733','Clemson':'#F56600','Florida':'#0021A5','Florida State':'#782F40','Miami':'#005030','Tennessee':'#FF8200','LSU':'#461D7C'};
const players=data.players.map(v=>({year:v[0],name:v[1],rank:v[2],rating:v[3],stars:v[4],position:v[5],hs:v[6],city:v[7],state:v[8],lat:v[9],lon:v[10],commit:v[11],url:v[12]}));const schools=data.schools;
function world(lon,lat){lat=Math.max(-84,Math.min(84,lat));return [(lon+180)/360,(1-Math.log(Math.tan(Math.PI/4+lat*rad/2))/Math.PI)/2];}
function inverse(x,y){return [x*360-180,Math.atan(Math.sinh(Math.PI*(1-2*y)))/rad];}
function distance(a,b){const v=Math.sin((a.lat-b.lat)*rad/2)**2+Math.cos(a.lat*rad)*Math.cos(b.lat*rad)*Math.sin((a.lon-b.lon)*rad/2)**2;return 2*R*Math.asin(Math.sqrt(Math.min(1,v)));}
function circle(s,miles){return Array.from({length:121},(_,i)=>{let b=i/120*2*Math.PI,p=s.lat*rad,l=s.lon*rad,d=miles/R;let lat=Math.asin(Math.sin(p)*Math.cos(d)+Math.cos(p)*Math.sin(d)*Math.cos(b));let lon=l+Math.atan2(Math.sin(b)*Math.sin(d)*Math.cos(p),Math.cos(d)-Math.sin(p)*Math.sin(lat));return [lon/rad,lat/rad];});}
players.forEach(p=>{if(Number.isFinite(p.lat)&&Number.isFinite(p.lon))p.xy=world(p.lon,p.lat);});schools.forEach(s=>{s.xy=world(s.lon,s.lat);s.color=colors[s.name]||'#344E64';});
const defaultRegion='dmv',defaultBandwidth=15;
const schoolFocusMinZoom=5.5;
const schoolScaleMiles=500, detailScaleMiles=200, circleScaleMiles=150;
let commitmentMode=false;
let localPivotOrder='school';
let accessPool=[],tableKey=null;
let peerGroup='conference',showPeerAverage=true,showPeerRank=true;
let W=1000,H=600,z=3.5,cx=world(-97,38)[0],cy=world(-97,38)[1],filtered=[],mapped=[],years=17,lockedPeak=null,currentPeak=1,hits=[],statCache=null,selected=null,lastTouches=new Map(),drag=null,renderQueued=false;
let sf={type:'blue',first:2010,last:2026,bandwidth:defaultBandwidth,radius:100,school:'',inside:false};
const statePolys=data.states.features.flatMap(f=>{const g=f.geometry;return (g.type==='Polygon'?[g.coordinates[0]]:g.coordinates.map(p=>p[0])).map(r=>({name:f.properties.name,ring:r.map(p=>world(p[0],p[1]))}));});
for(let y=2010;y<=2026;y++){for(const id of ['first','last']){const o=document.createElement('option');o.value=y;o.textContent=y;$(id).append(o);}}$('last').value=2026;
const schoolOptions = DashboardOptions.markup(schools.map(s => [s.name, s.name, s.conference || 'Independent']));
for (const id of ['school', 'commitment-school']) $(id).insertAdjacentHTML('beforeend', schoolOptions);
const presets={us:[-97,38,3.5],nc:[-79.5,35.5,6],texas:[-99,31.5,4.7],southeast:[-84,32.7,4.9],california:[-119.5,36.5,4.7],hawaii:[-157,20.8,6],alaska:[-153,64,3.5]};
function screen(xy){let dx=xy[0]-cx;if(dx>.5)dx--;if(dx<-.5)dx++;const scale=256*2**z;return [W/2+dx*scale,H/2+(xy[1]-cy)*scale];}
function unproject(x,y){const scale=256*2**z;return inverse(cx+(x-W/2)/scale,cy+(y-H/2)/scale);}
function yearsLabel(){return sf.first===sf.last?String(sf.first):sf.first+'–'+sf.last;}
function esc(v){return String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function fmt(n){return n.toLocaleString(undefined,{maximumFractionDigits:1});}
function readFilters(event){
  sf={type:$('threshold').value,first:+$('first').value,last:+$('last').value,bandwidth:+$('bandwidth').value,radius:+$('radius').value,school:$('school').value,inside:$('inside').checked};
  if(sf.first>sf.last){sf.last=sf.first;$('last').value=sf.last;}
  years=sf.last-sf.first+1;
  selected=schools.find(s=>s.name===sf.school);
  if(!selected)commitmentMode=false;
  $('inside-field').hidden=!selected||commitmentMode;
  $('inside').disabled=!selected||!sf.radius||commitmentMode;
  if(!selected||!sf.radius){sf.inside=false;$('inside').checked=false;}
  $('locations-view').setAttribute('aria-pressed',String(!commitmentMode));
  $('commitments-view').setAttribute('aria-pressed',String(commitmentMode));
  $('commitment-school-field').hidden=!commitmentMode;
  $('commitment-school').value=sf.school;
  for(const id of ['heat-settings','points-setting','legend'])$(id).hidden=commitmentMode;
  $('commitment-breakdown').hidden=!commitmentMode;
  $('pool-label').textContent=commitmentMode?'mapped / filtered commitments':'mapped / filtered recruits';
  $('download').textContent=commitmentMode?'Download filtered commitments':'Download filtered data';
  const pool=players.filter(p=>p.year>=sf.first&&p.year<=sf.last&&
    (sf.type==='blue'?p.stars>=4:sf.type==='five'?p.stars===5:Number.isFinite(p.rank)&&p.rank<=+sf.type));
  accessPool=pool.filter(p=>p.xy);
  filtered=commitmentMode?pool.filter(p=>p.commit===selected.name):
    pool.filter(p=>!sf.inside||(p.xy&&distance(p,selected)<=sf.radius));
  mapped=filtered.filter(p=>p.xy);
  statCache=new Map();
  tableKey=null;
  if(event?.target?.id!=='radius'){
    lockedPeak=null;
    if($('scale').value==='lock')$('scale').value='auto';
  }
  if(commitmentMode)showCommitments(pool,selected);
  if(selected)showSchool(selected);
  else $('details').innerHTML=initialDetails;
  renderSoon();
}
const initialDetails=$('details').innerHTML;

const commitmentBands=[
  ['local','Local','0–100 miles'],
  ['regional','Regional','Over 100 through 250 miles'],
  ['outside','Outside region','Over 250 miles'],
  ['unknown','Unknown distance','No usable location']
];
function commitmentBreakdown(pool,school){
  const bands=Object.fromEntries(commitmentBands.map(([key])=>[key,{eligible:0,commits:[]}]));
  for(const recruit of pool){
    const miles=recruit.xy?distance(recruit,school):null;
    const key=miles===null?'unknown':miles<=100?'local':miles<=250?'regional':'outside';
    bands[key].eligible++;
    if(recruit.commit===school.name)bands[key].commits.push({recruit,miles});
  }
  return bands;
}
function showCommitments(pool,school){
  const bands=commitmentBreakdown(pool,school);
  const open=new Set([...$('commitment-bands').querySelectorAll('details[open]')].map(panel=>panel.dataset.band));
  const percent=(n,d)=>d?(100*n/d).toFixed(1)+'%':'—';
  $('commitment-title').textContent=school.name+' commitments';
  $('commitment-method').textContent=yearsLabel()+' · '+$('threshold').selectedOptions[0].textContent+
    '. Capture uses eligible recruits in each band. Commitment share includes recruits with unknown locations. Counts cover the selected classes regardless of the map view.';
  $('commitment-bands').innerHTML=commitmentBands.map(([key,label,range])=>{
    const {eligible,commits}=bands[key];
    const capture=key==='local'||key==='regional'
      ? `<span>Capture rate <strong>${percent(commits.length,eligible)}</strong> (${fmt(commits.length)} of ${fmt(eligible)} eligible)</span>`
      : '';
    return `<details class="commitment-band" data-band="${key}"${open.has(key)?' open':''}>
      <summary><strong>${label}</strong> · ${range}<span class="commitment-band-stats">
      <span><strong>${fmt(commits.length)}</strong> ${commits.length===1?'commitment':'commitments'}</span>
      <span>Commitment share <strong>${percent(commits.length,filtered.length)}</strong></span>${capture}</span></summary>
      ${commitmentRecords(commits)}</details>`;
  }).join('');
}
function commitmentRecords(commits){
  if(!commits.length)return '<p>No commitments match these filters.</p>';
  const records=[...commits].sort((a,b)=>b.recruit.year-a.recruit.year||a.recruit.rank-b.recruit.rank);
  return `<div class="tablewrap recruit-records"><table><thead><tr>
    <th scope="col">Recruit</th><th scope="col">Position</th><th scope="col">Class</th>
    <th scope="col">National rank</th><th scope="col">High school</th><th scope="col">Listed city</th>
    <th scope="col">Stars</th><th scope="col">Rating</th><th scope="col">Distance</th>
    </tr></thead><tbody>${records.map(({recruit:p,miles})=>{
      const name=esc(p.name);
      const link=p.url?.startsWith('https://')?`<a href="${esc(p.url)}" target="_blank" rel="noopener">${name}</a>`:name;
      const place=[p.city,p.state].filter(Boolean).join(', ');
      return `<tr><td>${link}</td><td>${esc(p.position||'—')}</td><td>${p.year}</td>
        <td>${esc(p.rank??'—')}</td><td>${esc(p.hs||'—')}</td><td>${esc(place||'—')}</td>
        <td>${esc(p.stars??'—')}</td><td>${esc(p.rating??'—')}</td>
        <td>${miles===null?'—':fmt(miles)+' mi'}</td></tr>`;
    }).join('')}</tbody></table></div>`;
}
function schoolStats(s){
  if(!statCache.has(s.name)){
    const local=sf.radius?accessPool.filter(p=>distance(p,s)<=sf.radius):[];
    const captured=local.filter(p=>p.commit===s.name).length;
    statCache.set(s.name,{school:s,local,n:local.length,captured,per:local.length/years,
      capture:local.length?100*captured/local.length:null});
  }
  return statCache.get(s.name);
}
function renderSoon(){if(renderQueued)return;renderQueued=true;requestAnimationFrame(()=>{renderQueued=false;render();});}
function statePaths(){ctx.beginPath();for(const f of statePolys){let prev=null;for(let i=0;i<f.ring.length;i++){const p=screen(f.ring[i]);if(!i||prev&&Math.abs(p[0]-prev[0])>W*1.5)ctx.moveTo(...p);else ctx.lineTo(...p);prev=p;}ctx.closePath();}}
function density(){const step=8,nx=Math.ceil(W/step),ny=Math.ceil(H/step),grid=new Float32Array(nx*ny),scale=256*2**z,amplitude=10000/(2*Math.PI*sf.bandwidth**2*years);
for(const p of mapped){const [x,y]=screen(p.xy);const sigma=sf.bandwidth/(2*Math.PI*R*Math.cos(p.lat*rad))*scale;const radius=3*sigma;if(x+radius<0||x-radius>W||y+radius<0||y-radius>H)continue;const a=Math.max(0,Math.floor((x-radius)/step)),b=Math.min(nx-1,Math.ceil((x+radius)/step)),c=Math.max(0,Math.floor((y-radius)/step)),d=Math.min(ny-1,Math.ceil((y+radius)/step));const inv=1/(2*sigma*sigma);
for(let gy=c;gy<=d;gy++){const dy=(gy+.5)*step-y;for(let gx=a;gx<=b;gx++){const dx=(gx+.5)*step-x;const q=(dx*dx+dy*dy)*inv;if(q<=4.5)grid[gy*nx+gx]+=amplitude*Math.exp(-q);}}}
let peak=0;for(const v of grid)if(v>peak)peak=v;currentPeak=Math.max(peak,.01);const max=lockedPeak??currentPeak;const off=document.createElement('canvas');off.width=nx;off.height=ny;const oc=off.getContext('2d');const im=oc.createImageData(nx,ny);const stops=[[255,255,204],[255,207,101],[255,128,53],[227,38,36],[128,0,38]];
for(let i=0;i<grid.length;i++){if(grid[i]<.001)continue;const t=Math.pow(Math.min(1,grid[i]/max),.6)*4,k=Math.min(3,Math.floor(t)),f=t-k;for(let c=0;c<3;c++)im.data[i*4+c]=stops[k][c]*(1-f)+stops[k+1][c]*f;im.data[i*4+3]=Math.min(235,grid[i]/max*150+75);}oc.putImageData(im,0,0);ctx.imageSmoothingEnabled=true;ctx.drawImage(off,0,0,W,H);
$('peak').textContent=fmt(max);$('scaleNote').textContent=lockedPeak===null?'Scale follows visible region':'Color scale locked';}
function renderMetrics(viewCount){
  $('pool').textContent=fmt(mapped.length)+' / '+fmt(filtered.length);
  $('annual').textContent=fmt(viewCount/years);
  $('coverage').textContent=filtered.length?(mapped.length/filtered.length*100).toFixed(1)+'%':'—';
}
function campusVisible(s){const [x,y]=screen(s.xy);return x>=-50&&x<=W+50&&y>=-50&&y<=H+50;}
function drawCircle(s,miles,dashed=false){
  ctx.beginPath();
  circle(s,miles).forEach((point,i)=>{const [x,y]=screen(world(...point));if(i)ctx.lineTo(x,y);else ctx.moveTo(x,y);});
  ctx.strokeStyle=s.color;ctx.lineWidth=s===selected?2.5:2;ctx.globalAlpha=.8;
  if(dashed)ctx.setLineDash([6,4]);
  ctx.stroke();
  if(dashed)ctx.setLineDash([]);
  ctx.globalAlpha=1;
}
function drawSchools(scaleMiles){
  const mode=$('schoolMode').value;
  const show=mode==='on'||mode==='auto'&&scaleMiles<schoolScaleMiles;
  const visible=commitmentMode?[selected]:schools.filter(s=>campusVisible(s)||s===selected);
  const ss=show?visible:[];
  const circles=show&&$('circles').checked&&scaleMiles<=circleScaleMiles&&(commitmentMode||sf.radius>0);
  if(circles)ss.forEach(s=>{
    drawCircle(s,commitmentMode?100:sf.radius);
    if(commitmentMode)drawCircle(s,250,true);
  });
  for(const s of ss){
    const [x,y]=screen(s.xy);
    ctx.beginPath();ctx.arc(x,y,6,0,Math.PI*2);ctx.fillStyle=s.color;ctx.fill();
    ctx.strokeStyle='white';ctx.lineWidth=2;ctx.stroke();ctx.font='600 12px system-ui';
    ctx.lineWidth=4;ctx.strokeStyle='white';ctx.strokeText(s.name,x+10,y-7);
    ctx.fillStyle=s.color;ctx.fillText(s.name,x+10,y-7);
    hits.push({kind:'school',s,x,y});
  }
  $('zoomNote').textContent=(circles
    ? commitmentMode?'Campus circles: 100 mi solid · 250 mi dashed':`Campus circles: ${sf.radius} miles`
    : show&&$('circles').checked&&(commitmentMode||sf.radius>0)?'Distance circles appear at 150 miles or less'
    : show?'Campus markers':mode==='off'?'Campus markers hidden':'Campus markers appear below 500 miles')+' · '+yearsLabel();
}
function drawRecruits(scaleMiles){
  const show=scaleMiles<=detailScaleMiles&&(commitmentMode||$('points').checked);
  const cities=new Map();
  let viewCount=0;
  for(const p of mapped){
    const [x,y]=screen(p.xy);
    if(x<0||x>=W||y<0||y>=H)continue;
    viewCount++;
    if(!show)continue;
    const key=p.lat+','+p.lon;
    if(!cities.has(key))cities.set(key,{x,y,ps:[]});
    cities.get(key).ps.push(p);
  }
  for(const c of cities.values()){
    ctx.beginPath();ctx.arc(c.x,c.y,Math.min(10,2.5+Math.sqrt(c.ps.length)),0,Math.PI*2);
    ctx.fillStyle=commitmentMode?selected.color:'#5b1221';ctx.fill();
    ctx.strokeStyle='white';ctx.lineWidth=.7;ctx.stroke();hits.push({kind:'recruits',...c});
  }
  return viewCount;
}
function captureText(count,total){
  if(!total)return '—';
  const rate=100*count/total;
  if(rate>0&&rate<0.1)return '<0.1%';
  return rate>1&&rate<1.05?'>1%':fmt(rate)+'%';
}
function table(){
  const inView=schools.filter(s=>campusVisible(s)||s===selected);
  const key=inView.map(s=>s.name).join('|');
  if(key===tableKey)return;
  tableKey=key;
  const stats=inView.map(schoolStats).sort((a,b)=>b.n-a.n||a.school.name.localeCompare(b.school.name));
  const rows=[];
  for(const v of stats){
    rows.push(`<tr><td><button type="button" data-school="${esc(v.school.name)}">${TeamLogos.label(v.school.name)}</button></td><td data-sort-value="${v.per}">${sf.radius?fmt(v.per):'—'}</td><td data-sort-value="${v.captured/years}">${sf.radius?fmt(v.captured/years):'—'}</td><td data-sort-value="${v.capture??'—'}">${esc(captureText(v.captured,v.n))}</td></tr>`);
  }
  $('schoolRows').innerHTML=rows.join('');
  $('detailTitle').textContent=sf.radius?`School access · ${sf.radius}-mile radius`:'School access';
  $('detailHint').textContent=!stats.length?'No campuses in this view. Pan or zoom out to see more schools.':
    !sf.radius?'Select a radius to see recruit counts and capture rates.':
    `Annual counts use ${yearsLabel()}. Capture is the share of recruits inside each school’s circle who committed to that school.`;
}
function render(){
  if(!W||!H)return;
  ctx.clearRect(0,0,W,H);ctx.fillStyle='#e9eff4';ctx.fillRect(0,0,W,H);
  statePaths();ctx.fillStyle='#faf9ef';ctx.fill();
  if(!commitmentMode)density();
  statePaths();ctx.strokeStyle='#8f9ba6';ctx.lineWidth=.7;ctx.stroke();
  hits=[];
  const scaleMiles=mapScaleMiles();
  renderMetrics(drawRecruits(scaleMiles));
  drawSchools(scaleMiles);
  table();
  drawScale(scaleMiles);saveHash();
}
function mapScaleMiles(){
  const [leftLon,leftLat]=unproject(W-140,H-55);
  const [rightLon,rightLat]=unproject(W-40,H-55);
  return Math.round(distance({lon:leftLon,lat:leftLat},{lon:rightLon,lat:rightLat}));
}
function drawScale(miles){ctx.fillStyle='#ffffffdf';ctx.fillRect(W-155,H-75,140,35);ctx.strokeStyle='#303d48';ctx.lineWidth=2;ctx.beginPath();ctx.moveTo(W-140,H-65);ctx.lineTo(W-140,H-55);ctx.lineTo(W-40,H-55);ctx.lineTo(W-40,H-65);ctx.stroke();ctx.fillStyle='#303d48';ctx.font='11px system-ui';ctx.fillText(miles+' miles',W-135,H-43);}
function resize(){const box=canvas.getBoundingClientRect();W=Math.round(box.width);H=Math.round(box.height);const dpr=Math.min(2,window.devicePixelRatio||1);canvas.width=W*dpr;canvas.height=H*dpr;ctx.setTransform(dpr,0,0,dpr,0,0);renderSoon();}
function zoom(amount,x=W/2,y=H/2){const scale=256*2**z;const wx=cx+(x-W/2)/scale,wy=cy+(y-H/2)/scale;z=Math.max(2,Math.min(11,z+amount));const ns=256*2**z;cx=wx-(x-W/2)/ns;cy=wy-(y-H/2)/ns;renderSoon();}
function goPreset(key){
  if(key==='dmv'){
    // Fit the core DMV and its neighboring campuses without clipping the region on phones.
    const [west,north]=world(-81.1,41.12),[east,south]=world(-74.15,36.9);
    const rect=canvas.getBoundingClientRect();
    cx=(west+east)/2;cy=(north+south)/2;
    z=Math.log2(Math.min((rect.width-28)/(east-west),(rect.height-32)/(south-north))/256);
  }else{
    const p=presets[key]||presets.us;
    [cx,cy]=world(p[0],p[1]);z=p[2]+Math.log2(Math.max(.45,W/1100));
  }
  renderSoon();
}
function focusSchool(name){
  $('school').value=name;
  readFilters();
  if(!selected)return;
  [cx,cy]=selected.xy;
  z=Math.max(schoolFocusMinZoom,6.3+Math.log2(Math.max(.45,W/1100)));
  $('region').value='';
  renderSoon();
}
$('locations-view').onclick=()=>{
  if(!commitmentMode)return;
  commitmentMode=false;readFilters();
};
$('commitments-view').onclick=()=>{
  if(commitmentMode)return;
  commitmentMode=true;
  if(!$('school').value)$('school').value='Maryland';
  readFilters();
};
$('commitment-school').onchange=()=>focusSchool($('commitment-school').value);

function localPivotGroups(records, dimension, school){
  const buckets=new Map();
  for(const recruit of records){
    const key=dimension==='year'?recruit.year:recruit.commit||'';
    if(!buckets.has(key)) buckets.set(key,[]);
    buckets.get(key).push(recruit);
  }
  const compare=dimension==='year'
    ?([a],[b])=>b-a
    :([a,aRecruits],[b,bRecruits])=>Number(b===school)-Number(a===school)
      || Number(!a)-Number(!b) || bRecruits.length-aRecruits.length || a.localeCompare(b);
  return [...buckets].sort(compare)
    .map(([key,recruits])=>({
      key,label:dimension==='year'?key+' class':key||'Commitment not listed',recruits
    }));
}

function renderLocalPivot(container,records,school,order){
  if(!records.length){
    container.innerHTML='<p>No local recruits match these filters.</p>';
    return;
  }
  const second=order==='year'?'school':'year';
  const groups=localPivotGroups(records,order,school).map(group=>({
    ...group, children:localPivotGroups(group.recruits,second,school)
  }));
  const yearTotals=new Map(localPivotGroups(records,'year',school).map(group=>[group.key,group.recruits.length]));
  const capturedIn=pool=>pool.filter(recruit=>recruit.commit===school).length;
  const groupRow=(group,depth,index,child=-1)=>{
    const dimension=depth===0?order:second;
    const poolSize=depth===0?records.length:groups[index].recruits.length;
    const rate=dimension==='school'
      ?group.key?captureText(group.recruits.length,poolSize):'—'
      :depth>0&&!groups[index].key?'—':captureText(depth===0?capturedIn(group.recruits):group.recruits.length,yearTotals.get(group.key));
    return `<tr class="local-pivot-group" data-depth="${depth}">
      <th scope="row"><button type="button" class="row-disclosure" aria-expanded="false" data-group="${index}" data-child="${child}">
        ${esc(group.label)}</button></th>
      <td>${group.recruits.length.toLocaleString()}</td><td>${esc(rate)}</td><td></td></tr>`;
  };
  const sets=new Map();
  const groupRows=(rows,depth,parent=-1)=>{
    const dimension=depth===0?order:second;
    const total=depth===0?records.length:groups[parent].recruits.length;
    const main=[],low=[];
    rows.forEach((group,i)=>{
      const row=depth===0?groupRow(group,depth,i):groupRow(group,depth,parent,i);
      const isLow=dimension==='school'&&group.key&&group.recruits.length*100<=total;
      (isLow?low:main).push(row);
    });
    if(low.length){
      sets.set(parent,low.join(''));
      main.push(`<tr data-depth="${depth}"><td colspan="4"><button type="button" class="pivot-show-more"
        data-low-capture="${parent}" aria-expanded="false">Show more · ${low.length} at 1% or lower</button></td></tr>`);
    }
    return main.join('');
  };
  const removeFollowing=(row,shouldRemove)=>{
    while(row.nextElementSibling&&shouldRemove(row.nextElementSibling))row.nextElementSibling.remove();
  };
  container.innerHTML=`<p class="peer-note">Capture uses all local recruits in the selected classes, or that class’s local recruits on year rows. The grand total and top-level year rows show the focused school’s rate.</p>
    <table class="local-pivot" data-own-sort aria-label="Local recruits by class year and commitment school">
    <thead><tr><th scope="col">Group / recruit</th><th scope="col">Recruits</th><th scope="col">Capture</th><th scope="col">Rank</th></tr></thead>
    <tbody><tr class="local-pivot-total"><th scope="row">Grand total</th><td>${records.length.toLocaleString()}</td>
    <td>${captureText(capturedIn(records),records.length)}</td><td></td></tr>
    ${groupRows(groups,0)}</tbody></table>`;
  container.querySelector('tbody').onclick=event=>{
    const toggle=event.target.closest('button[data-low-capture]');
    if(toggle){
      const row=toggle.closest('tr');
      const depth=Number(row.dataset.depth);
      const expanded=toggle.getAttribute('aria-expanded')==='true';
      if(expanded)removeFollowing(row,next=>Number(next.dataset.depth)>=depth);
      else row.insertAdjacentHTML('afterend',sets.get(Number(toggle.dataset.lowCapture)));
      if(!expanded)toggle.dataset.label=toggle.textContent;
      toggle.setAttribute('aria-expanded',String(!expanded));
      toggle.textContent=expanded?toggle.dataset.label:'Show fewer';
      return;
    }
    const button=event.target.closest('button[data-group]');
    if(!button) return;
    const row=button.closest('tr');
    const depth=Number(row.dataset.depth);
    if(button.getAttribute('aria-expanded')==='true'){
      removeFollowing(row,next=>Number(next.dataset.depth)>depth);
      button.setAttribute('aria-expanded','false');
      return;
    }
    const index=Number(button.dataset.group);
    const group=groups[index];
    const html=depth===0
      ?groupRows(group.children,1,index)
      :[...group.children[Number(button.dataset.child)].recruits]
        .sort((a,b)=>(a.rank??Infinity)-(b.rank??Infinity)||a.name.localeCompare(b.name))
        .map(recruit=>{
          const name=esc(recruit.name);
          const link=recruit.url?.startsWith('https://')
            ?`<a href="${esc(recruit.url)}" target="_blank" rel="noopener">${name}</a>`:name;
          return `<tr data-depth="2"><th scope="row">${link}</th><td></td><td></td><td>${esc(recruit.rank??'—')}</td></tr>`;
        }).join('');
    row.insertAdjacentHTML('afterend',html);
    button.setAttribute('aria-expanded','true');
  };
}

function peerBar(target,peers,key,label,unit){
  const value=target[key];
  if(value===null)return `<p>${label} · No local recruits</p>`;
  const sample=peers.filter(peer=>peer[key]!==null);
  const rates=sample.map(peer=>peer[key]);
  const total=sample.reduce((sum,peer)=>sum+peer.n,0);
  const average=sample.length?(key==='capture'?
    100*sample.reduce((sum,peer)=>sum+peer.captured,0)/total:
    total/sample.length/years):null;
  const max=Math.max(1,Math.ceil(Math.max(value,...rates)));
  const stats=PeerContext.stats(value,[value,...rates]);
  const tick=showPeerAverage&&average!==null;
  return `<div class="recruit-peer-row">
    <strong>${label} · ${fmt(value)}${unit}</strong>
    ${tick?`<small>Peer avg ${fmt(average)}${unit}</small>`:''}
    ${showPeerRank&&stats.rank!==null?`<span class="peer-badge">#${stats.rank} of ${stats.n} · ${Math.round(stats.percentile)}%ile</span>`:''}
    <div class="recruit-peer-track" aria-hidden="true">
      <div class="recruit-peer-fill" style="width:${100*value/max}%;background:${target.school.color}"></div>
      ${tick?`<span class="recruit-peer-tick" style="left:${100*average/max}%"></span>`:''}
    </div>
    ${!sample.length?'<small>No eligible peers in this group</small>':showPeerRank&&stats.rank===null?'<small>Rank requires at least three schools</small>':''}
  </div>`;
}
function showSchool(s){
  const target=schoolStats(s);
  $('details').innerHTML=`<h2>${esc(s.name)}</h2><p>${esc(s.conference)} · ${sf.radius} miles · ${yearsLabel()} · ${esc($('threshold').selectedOptions[0].textContent)}</p>
    <section aria-labelledby="recruit-peer-heading">
      <h3 id="recruit-peer-heading">Peer comparison</h3>
      <label for="recruit-peer-group">Compare with</label>
      <select id="recruit-peer-group"><option value="conference">${esc(s.conference||'Independent')}</option><option value="all">All mapped schools</option></select>
      <div class="recruit-peer-toggles">
        <label class="check"><input type="checkbox" id="recruit-peer-average"> Peer average tick</label>
        <label class="check"><input type="checkbox" id="recruit-peer-rank"> Rank and percentile</label>
      </div>
      <div id="recruit-peer-chart"></div>
      <p class="peer-note">Peers use the same class years, threshold and radius across the full dataset. The capture benchmark pools peer commitments and recruits inside their circles.</p>
    </section>
    <section aria-labelledby="local-recruit-heading"><h3 id="local-recruit-heading">Local recruit pivot</h3>
    <p>${fmt(target.captured)} of ${fmt(target.local.length)} local recruits list ${esc(s.name)} as their commitment across ${years} ${years===1?'class':'classes'}.</p>
    <label class="local-pivot-picker">Group rows by
      <select id="local-pivot-order">
        <option value="school">Commitment school → Year</option>
        <option value="year">Year → Commitment school</option>
      </select>
    </label>
    <div id="local-recruit-list"></div></section>`;
  const group=$('recruit-peer-group'),average=$('recruit-peer-average'),rank=$('recruit-peer-rank');
  group.value=peerGroup;
  average.checked=showPeerAverage;
  rank.checked=showPeerRank;
  const renderPeers=()=>{
    peerGroup=group.value;
    showPeerAverage=average.checked;
    showPeerRank=rank.checked;
    const peers=schools.filter(other=>other!==s&&(peerGroup==='all'||other.conference===s.conference)).map(schoolStats);
    $('recruit-peer-chart').innerHTML=sf.radius?[
      ['per','Local recruits per year',''],
      ['capture','Capture rate','%']
    ].map(([key,label,unit])=>peerBar(target,peers,key,label,unit)).join(''):
      '<p>Select a radius to compare schools.</p>';
  };
  group.onchange=average.onchange=rank.onchange=renderPeers;
  renderPeers();
  const control=$('local-pivot-order');
  control.value=localPivotOrder;
  const draw=()=>renderLocalPivot($('local-recruit-list'),target.local,s.name,control.value);
  control.onchange=()=>{
    localPivotOrder=control.value;
    draw();
    saveHash();
  };
  draw();
}
function showPlayers(ps){$('details').innerHTML=`<h2>${esc(ps[0].city)}, ${esc(ps[0].state)}</h2><p>${ps.length} matching recruits at this coordinate</p><ul>${[...ps].sort((a,b)=>b.year-a.year||a.rank-b.rank).map(p=>`<li><a target="_blank" rel="noopener" href="${esc(p.url)}">${esc(p.name)}</a> · ${p.year}<br>${p.stars}★ · #${p.rank} nationally · ${esc(p.position)} · ${p.rating??'—'}<br>${esc(p.hs)}<br>Destination: ${esc(p.commit||'Not displayed')}${PeerContext.comparison({value:p.rating,label:'Recruit rating · '+p.year+' · loaded dataset (not all national recruits)',format:fmt,cohorts:[{label:'Same class in loaded dataset',values:players.filter(x=>x.year===p.year).map(x=>x.rating)},{label:p.position+' · same class in loaded dataset',values:players.filter(x=>x.year===p.year&&x.position===p.position).map(x=>x.rating)}]})}</li>`).join('')}</ul>`;}
function hit(x,y){return [...hits].reverse().find(v=>Math.hypot(v.x-x,v.y-y)<12);}
canvas.addEventListener('wheel',e=>{if(document.documentElement.classList.contains('dashboard-embedded')&&!e.ctrlKey&&!e.metaKey)return;e.preventDefault();const r=canvas.getBoundingClientRect();zoom(e.deltaY<0?.35:-.35,e.clientX-r.left,e.clientY-r.top);},{passive:false});
canvas.addEventListener('dblclick',e=>{const r=canvas.getBoundingClientRect();zoom(1,e.clientX-r.left,e.clientY-r.top);});
canvas.addEventListener('pointerdown',e=>{canvas.setPointerCapture(e.pointerId);lastTouches.set(e.pointerId,{x:e.clientX,y:e.clientY});drag={x:e.clientX,y:e.clientY,cx,cy,moved:false};});
canvas.addEventListener('pointermove',e=>{if(lastTouches.has(e.pointerId)){const old=lastTouches.get(e.pointerId);if(lastTouches.size===2){const other=[...lastTouches].find(([id])=>id!==e.pointerId)[1];const d0=Math.hypot(old.x-other.x,old.y-other.y),d1=Math.hypot(e.clientX-other.x,e.clientY-other.y);const r=canvas.getBoundingClientRect();if(d0>0&&d1>0)zoom(Math.log2(d1/d0),(e.clientX+other.x)/2-r.left,(e.clientY+other.y)/2-r.top);drag.moved=true;}else if(drag){let dx=e.clientX-old.x,dy=e.clientY-old.y;if(Math.hypot(e.clientX-drag.x,e.clientY-drag.y)>4)drag.moved=true;cx-=dx/(256*2**z);cy=Math.max(.01,Math.min(.99,cy-dy/(256*2**z)));renderSoon();}lastTouches.set(e.pointerId,{x:e.clientX,y:e.clientY});}else{const r=canvas.getBoundingClientRect(),h=hit(e.clientX-r.left,e.clientY-r.top);$('tooltip').hidden=!h;if(h)$('tooltip').textContent=h.kind==='school'?h.s.name:h.ps[0].city+', '+h.ps[0].state+' · '+h.ps.length+(commitmentMode?' commitments':' recruits');}});
canvas.addEventListener('pointerup',e=>{if(drag&&!drag.moved){const r=canvas.getBoundingClientRect(),h=hit(e.clientX-r.left,e.clientY-r.top);if(h?.kind==='school'){if(!commitmentMode)focusSchool(h.s.name);}else if(h)showPlayers(h.ps);}lastTouches.delete(e.pointerId);if(!lastTouches.size)drag=null;});canvas.addEventListener('pointercancel',e=>{lastTouches.delete(e.pointerId);drag=null;});canvas.addEventListener('pointerleave',()=>{$('tooltip').hidden=true;});
canvas.addEventListener('keydown',e=>{const moves={ArrowLeft:[-.15,0],ArrowRight:[.15,0],ArrowUp:[0,-.15],ArrowDown:[0,.15]};if(moves[e.key]){e.preventDefault();cx+=moves[e.key][0]*W/(256*2**z);cy+=moves[e.key][1]*H/(256*2**z);renderSoon();}else if(e.key==='+'||e.key==='=')zoom(.5);else if(e.key==='-')zoom(-.5);});
$('plus').onclick=()=>zoom(.6);$('minus').onclick=()=>zoom(-.6);$('reset').onclick=()=>{$('region').value='us';goPreset('us');};$('region').onchange=()=>goPreset($('region').value);$('school').onchange=()=>focusSchool($('school').value);$('school-access').onclick=e=>{const button=e.target.closest('[data-school]');if(button)focusSchool(button.dataset.school);};
for(const id of ['threshold','first','last','bandwidth','radius','inside'])$(id).onchange=readFilters;for(const id of ['schoolMode','points','circles'])$(id).onchange=renderSoon;$('scale').onchange=()=>{lockedPeak=$('scale').value==='lock'?currentPeak:null;renderSoon();};
$('download').onclick=()=>{const fields=['class_year','player_name','national_rank','composite_rating','composite_stars','position','high_school_name','listed_city','listed_state','latitude','longitude','commitment_school','player_url'];const quote=v=>'"'+String(v??'').replaceAll('"','""')+'"';const text=[fields,...filtered.map(p=>[p.year,p.name,p.rank,p.rating,p.stars,p.position,p.hs,p.city,p.state,p.lat,p.lon,p.commit,p.url])].map(r=>r.map(quote).join(',')).join('\r\n');const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type:'text/csv;charset=utf-8'}));a.download='recruits_'+sf.type+'_'+yearsLabel()+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);$('message').textContent='Exported '+filtered.length+' filtered '+(commitmentMode?'commitments':'recruits')+' (all regions).';};
function saveHash(){const p=new URLSearchParams({t:sf.type,a:sf.first,b:sf.last,z:z.toFixed(2),lon:inverse(cx,cy)[0].toFixed(4),lat:inverse(cx,cy)[1].toFixed(4),r:sf.radius,s:sf.school,i:sf.inside?'1':'0',bw:sf.bandwidth,c:$('schoolMode').value,circles:$('circles').checked?'1':'0',p:$('points').checked?'1':'0',sc:$('scale').value,pk:lockedPeak===null?'':lockedPeak.toFixed(4),view:commitmentMode?'commitments':'recruits',pivot:localPivotOrder==='year'?'year':''});history.replaceState(null,'','#'+p);}
$('reset-filters').onclick=()=>{
  commitmentMode=false;
  localPivotOrder='school';
  peerGroup='conference';
  showPeerAverage=showPeerRank=true;
  for(const [id,value] of Object.entries({threshold:'blue',first:'2010',last:'2026',bandwidth:String(defaultBandwidth),radius:'100',school:'',scale:'auto',schoolMode:'auto',region:defaultRegion})) $(id).value=value;
  $('inside').checked=false;$('points').checked=true;$('circles').checked=true;
  readFilters();goPreset(defaultRegion);
};
$('share').onclick=async()=>{try{await navigator.clipboard.writeText(location.href);$('message').textContent='View link copied.';}catch{window.prompt('Copy view link',location.href);}};
function restore(){let p=new URLSearchParams(location.hash.slice(1));commitmentMode=p.get('view')==='commitments';localPivotOrder=p.get('pivot')==='year'?'year':'school';const opts={threshold:p.get('t'),first:p.get('a'),last:p.get('b'),radius:p.get('r'),school:p.get('s'),bandwidth:p.get('bw'),schoolMode:p.get('c')};for(const [id,value]of Object.entries(opts))if(value!==null&&[...$(id).options].some(o=>o.value===value))$(id).value=value;$('inside').checked=p.get('i')==='1';$('circles').checked=p.get('circles')!=='0';if(p.has('p'))$('points').checked=p.get('p')==='1';if(p.has('z')&&p.has('lon')&&p.has('lat')&&[p.get('z'),p.get('lon'),p.get('lat')].every(v=>Number.isFinite(+v))){z=Math.max(2,Math.min(11,+p.get('z')));[cx,cy]=world(+p.get('lon'),+p.get('lat'));}else{$('region').value=defaultRegion;goPreset(defaultRegion);}}
const savedScale=new URLSearchParams(location.hash.slice(1));restore();readFilters();if(savedScale.get('sc')==='lock'&&+savedScale.get('pk')>0){lockedPeak=+savedScale.get('pk');$('scale').value='lock';}new ResizeObserver(resize).observe(canvas);window.addEventListener('hashchange',()=>{restore();readFilters();});
})();
