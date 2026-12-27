/* No remote scripts, tiles, keys or analytics. */
(()=>{'use strict';
const data=D,$=id=>document.getElementById(id),canvas=$('map'),ctx=canvas.getContext('2d'),R=3958.7613,rad=Math.PI/180;
const colors={'Maryland':'#E03A3E','NC State':'#CC0000','Penn State':'#041E42','North Carolina':'#4B9CD3','Duke':'#003087','Wake Forest':'#806528','Baylor':'#154734','Virginia':'#232D4B','Virginia Tech':'#630031','West Virginia':'#002855','Rutgers':'#CC0033','Pittsburgh':'#003594','Ohio State':'#BB0000','Michigan':'#00274C','Alabama':'#9E1B32','Georgia':'#BA0C2F','Texas':'#BF5700','USC':'#990000','UCLA':'#2774AE','Notre Dame':'#0C2340','Oregon':'#154733','Clemson':'#F56600','Florida':'#0021A5','Florida State':'#782F40','Miami':'#005030','Tennessee':'#FF8200','LSU':'#461D7C'};

// Correct a transfer on the archived profile before building both the map and comparison tables.
// https://olemisssports.com/news/2024/11/14/mens-basketball-mens-basketball-adds-pair-for-class-of-2025-signing-day
const jordan=data.players.find(p=>p[0]===2025&&p[12]?.includes('tylis-jordan-46136511/'));
if(jordan?.[11]==='Georgia Tech')jordan[11]='Ole Miss';

// Professional destinations are not college commitments. Keep their status for display.
const proRows=new Set(data.players.filter(v=>['Professional','Westchester Knicks'].includes(v[11])));
for(const row of proRows)row[11]=null;
const players=data.players.map((v,i)=>({status:proRows.has(v)?'Professional':({C:"Committed",S:"Signed",E:"Enrolled"})[profileStatus[i]]||"Unknown",year:v[0],name:v[1],rank:v[2],rating:v[3],stars:v[4],position:v[5],hs:v[6],city:v[7],state:v[8],lat:v[9],lon:v[10],commit:v[11],url:v[12]||v[14]}));const schools=data.schools;
function world(lon,lat){lat=Math.max(-84,Math.min(84,lat));return [(lon+180)/360,(1-Math.log(Math.tan(Math.PI/4+lat*rad/2))/Math.PI)/2];}
function inverse(x,y){return [x*360-180,Math.atan(Math.sinh(Math.PI*(1-2*y)))/rad];}
function distance(a,b){const v=Math.sin((a.lat-b.lat)*rad/2)**2+Math.cos(a.lat*rad)*Math.cos(b.lat*rad)*Math.sin((a.lon-b.lon)*rad/2)**2;return 2*R*Math.asin(Math.sqrt(Math.min(1,v)));}
function circle(s,miles){return Array.from({length:121},(_,i)=>{let b=i/120*2*Math.PI,p=s.lat*rad,l=s.lon*rad,d=miles/R;let lat=Math.asin(Math.sin(p)*Math.cos(d)+Math.cos(p)*Math.sin(d)*Math.cos(b));let lon=l+Math.atan2(Math.sin(b)*Math.sin(d)*Math.cos(p),Math.cos(d)-Math.sin(p)*Math.sin(lat));return [lon/rad,lat/rad];});}
players.forEach(p=>{if(Number.isFinite(p.lat)&&Number.isFinite(p.lon))p.xy=world(p.lon,p.lat);});schools.forEach(s=>{s.xy=world(s.lon,s.lat);s.color=colors[s.name]||'#344E64';});
const defaultRegion='dmv',defaultBandwidth=25;
const schoolFocusMinZoom=5.5;
const schoolScaleMiles=200, detailScaleMiles=200, circleScaleMiles=100;
let commitmentMode=false;
let localPivotOrder='school';
let accessPool=[],tableKey=null;
let peerGroup='conference',showPeerAverage=true,showPeerRank=true;
let W=1000,H=600,z=3.5,cx=world(-97,38)[0],cy=world(-97,38)[1],filtered=[],mapped=[],years=17,lockedPeak=null,currentPeak=1,hits=[],statCache=null,selected=null,lastTouches=new Map(),drag=null,renderQueued=false;
let sf={type:'200',first:2007,last:2026,bandwidth:defaultBandwidth,radius:50,school:'',inside:false};
const statePolys=data.states.features.flatMap(f=>{const g=f.geometry;return (g.type==='Polygon'?[g.coordinates[0]]:g.coordinates.map(p=>p[0])).map(r=>({name:f.properties.name,ring:r.map(p=>world(p[0],p[1]))}));});
for(let y=2007;y<=2027;y++){for(const id of ['first','last']){const o=document.createElement('option');o.value=y;o.textContent=y;$(id).append(o);}}$('last').value=2026;
const schoolOptions = DashboardOptions.markup(schools.map(s => [s.name, s.name, s.conference || 'Independent']));
for (const id of ['school', 'commitment-school']) $(id).insertAdjacentHTML('beforeend', schoolOptions);
const presets={us:[-97,38,3.5],nc:[-79.5,35.5,6],texas:[-99,31.5,4.7],southeast:[-84,32.7,4.9],california:[-119.5,36.5,4.7],hawaii:[-157,20.8,6],alaska:[-153,64,3.5]};
function screen(xy){let dx=xy[0]-cx;if(dx>.5)dx--;if(dx<-.5)dx++;const scale=256*2**z;return [W/2+dx*scale,H/2+(xy[1]-cy)*scale];}
function unproject(x,y){const scale=256*2**z;return inverse(cx+(x-W/2)/scale,cy+(y-H/2)/scale);}
function yearsLabel(){return sf.first===sf.last?String(sf.first):sf.first+'–'+sf.last;}
function esc(v){return String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function fmt(n){return n.toLocaleString(undefined,{maximumFractionDigits:1});}
let aggregate=false, classes=[], mapTotal=0, mapLocated=0;
function aggregateStats(s,radius){
  const sums=[0,0,0];
  for(const year of classes){
    const values=year.schools[s.name][radius];
    if(values)values.forEach((n,i)=>sums[i]+=n);
  }
  const [n,known,captured]=sums;
  return {school:s,n,known,captured,per:n/years,capture:known?100*captured/known:null};
}
function readAggregate(){
  const ratingClasses=ratingPools[sf.type];
  classes=Object.keys(ratingClasses).filter(y=>+y>=sf.first&&+y<=sf.last).map(y=>ratingClasses[y]);
  years=classes.length;
  for(const c of classes){
    if(!c.schools)c.schools=Object.fromEntries(c.stats.map(([count,cells,r50,r100,r150,r250,r500],i)=>
      [schools[i].name,{count,cells,50:r50,100:r100,150:r150,250:r250,500:r500}]));
  }
  const sources=classes.map(c=>commitmentMode?c.schools[selected.name]:c);
  mapTotal=sources.reduce((total,c)=>total+(c.count),0);
  mapped=sources.flatMap(c=>c.cells.map(([lat,lon,count])=>({lat,lon,count,xy:world(lon,lat)})));
  mapLocated=mapped.reduce((n,p)=>n+p.count,0);
  const known=classes.reduce((n,c)=>n+c.known,0);
  $('sample').textContent=fmt(classes.reduce((n,c)=>n+c.count,0))+' prospects · '+fmt(known)+' reported commitments · '+$('threshold').selectedOptions[0].textContent+(sf.last===2027?' · 2027 incomplete':'');
  if(commitmentMode){
    $('commitment-title').textContent=selected.name+' commitments';
    $('commitment-method').textContent=yearsLabel()+' · '+mapTotal+' reported · '+mapLocated+' mapped';
    const local=aggregateStats(selected,50).captured,regional=aggregateStats(selected,250).captured;
    $('commitment-bands').textContent='Within 50 miles · '+local+' | Over 50 to 250 · '+(regional-local)+' | Over 250 · '+(mapLocated-regional)+' | Unknown · '+(mapTotal-mapLocated);
  }
  if(selected)showSchool(selected);
  else $('details').innerHTML=initialDetails;
  $('details').insertAdjacentHTML('beforeend','<p>Heat uses quarter-degree grid cells. Campus totals use the original coordinates. Select a school and expand a class for player commitments.</p>');
  renderSoon();
}
function readFilters(event){
  aggregate=Object.hasOwn(ratingPools,$('threshold').value);
  for(const id of ['first','last']){
    const field=$(id);
    for(const option of field.options){
      const y=+option.value;
      option.hidden=option.disabled=!aggregate&&(y<2010||y===2015||y>2026);
    }
    if(field.selectedOptions[0]?.disabled){
      const y=+field.value;
      field.value=y<2010?'2010':y>2026?'2026':id==='first'?'2016':'2014';
    }
  }
  if(aggregate)$('inside').checked=false;
  $('comparison').hidden=$('download').hidden=aggregate;

  sf={type:$('threshold').value,first:+$('first').value,last:+$('last').value,bandwidth:+$('bandwidth').value,radius:+$('radius').value,school:$('school').value,inside:$('inside').checked};
  if(sf.first>sf.last){sf.last=sf.first;$('last').value=sf.last;}


  years=Math.max(1,sf.last-sf.first+1-Number(sf.first<=2015&&sf.last>=2015));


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
  if(aggregate){
    $('inside-field').hidden=$('points-setting').hidden=true;
    $('heat-settings').hidden=$('legend').hidden=false;
    statCache=new Map();tableKey=null;
    if(event?.target?.id!=='radius'){lockedPeak=null;$('scale').value='auto';}
    return readAggregate();
  }
  const pool=players.filter(p=>p.year>=sf.first&&p.year<=sf.last&&
    p.year!==2015&&p.rank<=+sf.type);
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
  updateComparison();
  if(commitmentMode)showCommitments(pool,selected);
  if(selected)showSchool(selected);
  else $('details').innerHTML=initialDetails;
  renderSoon();
}
const initialDetails=$('details').innerHTML;

const commitmentBands=[
  ['local','Local','0–50 miles'],
  ['regional','Regional','Over 50 through 250 miles'],
  ['outside','Outside region','Over 250 miles'],
  ['unknown','Unknown distance','No usable location']
];
function commitmentBreakdown(pool,school){
  const bands=Object.fromEntries(commitmentBands.map(([key])=>[key,{eligible:0,commits:[]}]));
  for(const recruit of pool){
    const miles=recruit.xy?distance(recruit,school):null;
    const key=miles===null?'unknown':miles<=50?'local':miles<=250?'regional':'outside';
    if(recruit.commit)bands[key].eligible++;
    if(recruit.commit===school.name)bands[key].commits.push({recruit,miles});
  }
  return bands;
}
function showCommitments(pool,school){
  const bands=commitmentBreakdown(pool,school);
  const open=new Set([...$('commitment-bands').querySelectorAll('details[open]')].map(panel=>panel.dataset.band));
  const percent=(n,d)=>d?(100*n/d).toFixed(1)+'%':'—';
  $('commitment-title').textContent=school.name+(' commitments');
  $('commitment-method').textContent=yearsLabel()+' · '+$('threshold').selectedOptions[0].textContent+
    '. Capture uses known destinations in each band. Destination share includes recruits with unknown locations. Counts cover the selected classes regardless of the map view.';
  $('commitment-bands').innerHTML=commitmentBands.map(([key,label,range])=>{
    const {eligible,commits}=bands[key];
    const capture=key==='local'||key==='regional'
      ? `<span>Capture rate <strong>${percent(commits.length,eligible)}</strong> (${fmt(commits.length)} of ${fmt(eligible)} eligible)</span>`
      : '';
    return `<details class="commitment-band" data-band="${key}"${open.has(key)?' open':''}>
      <summary><strong>${label}</strong> · ${range}<span class="commitment-band-stats">
      <span><strong>${fmt(commits.length)}</strong> ${(commits.length===1?'commitment':'commitments')}</span>
      <span>Destination share <strong>${percent(commits.length,filtered.length)}</strong></span>${capture}</span></summary>
      ${commitmentRecords(commits)}</details>`;
  }).join('');
}
function commitmentRecords(commits){
  if(!commits.length)return '<p>No destinations match these filters.</p>';
  const records=[...commits].sort((a,b)=>b.recruit.year-a.recruit.year||a.recruit.rank-b.recruit.rank);
  return `<div class="tablewrap recruit-records"><table><thead><tr>
    <th scope="col">Recruit</th><th scope="col">Position</th><th scope="col">Class</th>
    <th scope="col">National rank</th><th scope="col">High school</th><th scope="col">Listed city</th>
    <th scope="col">Provider</th><th scope="col">Rating</th><th scope="col">Distance</th>
    </tr></thead><tbody>${records.map(({recruit:p,miles})=>{
      const name=esc(p.name);
      const link=p.url?.startsWith('https://')?`<a href="${esc(p.url)}" target="_blank" rel="noopener">${name}</a>`:name;
      const place=[p.city,p.state].filter(Boolean).join(', ');
      return `<tr><td>${link}</td><td>${esc(p.position||'—')}</td><td>${p.year}</td>
        <td>${esc(p.rank??'—')}</td><td>${esc(p.hs||'—')}</td><td>${esc(place||'—')}</td>
        <td>247Sports · ${p.status}</td><td>${esc(p.rating??'—')}</td>
        <td>${miles===null?'—':fmt(miles)+' mi'}</td></tr>`;
    }).join('')}</tbody></table></div>`;
}
function schoolStats(s){
  if(aggregate)return aggregateStats(s,sf.radius);
  if(!statCache.has(s.name)){
    const local=sf.radius?accessPool.filter(p=>distance(p,s)<=sf.radius):[];
    const known=local.filter(p=>p.commit).length;
    const captured=local.filter(p=>p.commit===s.name).length;
    statCache.set(s.name,{school:s,local,known,n:local.length,captured,per:local.length/years,
      capture:known?100*captured/known:null});
  }
  return statCache.get(s.name);
}
function renderSoon(){if(renderQueued)return;renderQueued=true;requestAnimationFrame(()=>{renderQueued=false;render();});}
function statePaths(){ctx.beginPath();for(const f of statePolys){let prev=null;for(let i=0;i<f.ring.length;i++){const p=screen(f.ring[i]);if(!i||prev&&Math.abs(p[0]-prev[0])>W*1.5)ctx.moveTo(...p);else ctx.lineTo(...p);prev=p;}ctx.closePath();}}
function density(){const step=8,nx=Math.ceil(W/step),ny=Math.ceil(H/step),grid=new Float32Array(nx*ny),scale=256*2**z,amplitude=10000/(2*Math.PI*sf.bandwidth**2*years);
for(const p of mapped){const [x,y]=screen(p.xy);const sigma=sf.bandwidth/(2*Math.PI*R*Math.cos(p.lat*rad))*scale;const radius=3*sigma;if(x+radius<0||x-radius>W||y+radius<0||y-radius>H)continue;const a=Math.max(0,Math.floor((x-radius)/step)),b=Math.min(nx-1,Math.ceil((x+radius)/step)),c=Math.max(0,Math.floor((y-radius)/step)),d=Math.min(ny-1,Math.ceil((y+radius)/step));const inv=1/(2*sigma*sigma);
for(let gy=c;gy<=d;gy++){const dy=(gy+.5)*step-y;for(let gx=a;gx<=b;gx++){const dx=(gx+.5)*step-x;const q=(dx*dx+dy*dy)*inv;if(q<=4.5)grid[gy*nx+gx]+=(p.count||1)*amplitude*Math.exp(-q);}}}
let peak=0;for(const v of grid)if(v>peak)peak=v;currentPeak=Math.max(peak,.01);const max=lockedPeak??currentPeak;const off=document.createElement('canvas');off.width=nx;off.height=ny;const oc=off.getContext('2d');const im=oc.createImageData(nx,ny);const stops=[[255,255,204],[255,207,101],[255,128,53],[227,38,36],[128,0,38]];
for(let i=0;i<grid.length;i++){if(grid[i]<.001)continue;const t=Math.pow(Math.min(1,grid[i]/max),.6)*4,k=Math.min(3,Math.floor(t)),f=t-k;for(let c=0;c<3;c++)im.data[i*4+c]=stops[k][c]*(1-f)+stops[k+1][c]*f;im.data[i*4+3]=Math.min(235,grid[i]/max*150+75);}oc.putImageData(im,0,0);ctx.imageSmoothingEnabled=true;ctx.drawImage(off,0,0,W,H);
$('peak').textContent=fmt(max);$('scaleNote').textContent=lockedPeak===null?'Scale follows visible region':'Color scale locked';}
function renderMetrics(viewCount){
  const located=aggregate?mapLocated:mapped.length,total=aggregate?mapTotal:filtered.length;
  $('pool').textContent=fmt(located)+' / '+fmt(total);
  $('annual').textContent=fmt(viewCount/years);
  $('coverage').textContent=total?(located/total*100).toFixed(1)+'%':'—';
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
  const all=mode==='on'||(mode==='auto'&&scaleMiles<=schoolScaleMiles);
  const ss=mode==='off'?[]:commitmentMode?[selected]:
    schools.filter(s=>s===selected||(all&&campusVisible(s)));
  const show=all||ss.length>0;
  const circles=show&&$('circles').checked&&scaleMiles<=circleScaleMiles&&(commitmentMode||sf.radius>0);
  if(circles)ss.forEach(s=>{
    drawCircle(s,commitmentMode?50:sf.radius);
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
    ? commitmentMode?'Campus circles: 50 mi solid · 250 mi dashed':`Campus circles: ${sf.radius} miles`
    : show&&$('circles').checked&&(commitmentMode||sf.radius>0)?'Distance circles appear at 100 miles or less'
    : show?'Campus markers':mode==='off'?'Campus markers hidden':'Zoom to a 200-mile scale for campuses')+' · '+yearsLabel();
}
function drawRecruits(scaleMiles){
  const show=!aggregate&&scaleMiles<=detailScaleMiles&&(commitmentMode||$('points').checked);
  const cities=new Map();
  let viewCount=0;
  for(const p of mapped){
    const [x,y]=screen(p.xy);
    if(x<0||x>=W||y<0||y>=H)continue;
    viewCount+=p.count||1;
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
    rows.push(`<tr><td><button type="button" data-school="${esc(v.school.name)}">${TeamLogos.label(v.school.name)}</button></td><td data-sort-value="${v.per}">${sf.radius?fmt(v.per):'—'}</td><td data-sort-value="${v.captured/years}">${sf.radius?fmt(v.captured/years):'—'}</td><td data-sort-value="${v.capture??'—'}">${esc(captureText(v.captured,v.known))}</td></tr>`);
  }
  $('schoolRows').innerHTML=rows.join('');
  $('detailTitle').textContent=sf.radius?`School access · ${sf.radius}-mile radius`:'School access';
  $('detailHint').textContent=!stats.length?'No campuses in this view. Pan or zoom out to see more schools.':
    !sf.radius?'Select a radius to see recruit counts and capture rates.':
    `Annual counts use ${yearsLabel()}. Capture is the share of known local destinations going to each school.`;
}
function render(){
  if(!W||!H)return;
  ctx.clearRect(0,0,W,H);ctx.fillStyle='#e9eff4';ctx.fillRect(0,0,W,H);
  statePaths();ctx.fillStyle='#faf9ef';ctx.fill();
  if(aggregate||!commitmentMode)density();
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
      key,label:dimension==='year'?key+' class':key||'Unknown destination',recruits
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
  const knownCount=rs=>rs.filter(r=>r.commit).length;
  const yearTotals=new Map(localPivotGroups(records.filter(r=>r.commit),'year',school).map(group=>[group.key,group.recruits.length]));
  const capturedIn=pool=>pool.filter(recruit=>recruit.commit===school).length;
  const groupRow=(group,depth,index,child=-1)=>{
    const dimension=depth===0?order:second;
    const poolSize=knownCount(depth===0?records:groups[index].recruits);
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
    const total=knownCount(depth===0?records:groups[parent].recruits);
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
  container.innerHTML=`<p class="peer-note">Capture uses local recruits with known destinations in the selected classes, or that class’s local recruits on year rows. The grand total and top-level year rows show the focused school’s rate.</p>
    <table class="local-pivot" data-own-sort aria-label="Local recruits by class year and commitment school">
    <thead><tr><th scope="col">Group / recruit</th><th scope="col">Recruits</th><th scope="col">Capture</th><th scope="col">Rank</th></tr></thead>
    <tbody><tr class="local-pivot-total"><th scope="row">Grand total</th><td>${records.length.toLocaleString()}</td>
    <td>${captureText(capturedIn(records),knownCount(records))}</td><td></td></tr>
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
  const total=sample.reduce((sum,peer)=>sum+(key==="capture"?peer.known:peer.n),0);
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
async function requestLocal(filters){
  const url='https://basketball-local.terrapinalytics.workers.dev/local?'+new URLSearchParams(filters);
  const response=await fetch(url,{signal:AbortSignal.timeout(12000)});
  if(!response.ok)throw Error('Local detail unavailable');
  return response.json();
}
function localClasses(section,s){
  const radius=sf.radius,type=sf.type,school=s.name;
  section.innerHTML='<h3>Local commitments by class</h3>';
  if(!radius){section.insertAdjacentHTML('beforeend','<p>Select a circle radius to see nearby players.</p>');return;}
  const rows=classes.map((c,i)=>({year:sf.first+i,counts:c.schools[school][radius]})).reverse();
  section.insertAdjacentHTML('beforeend','<p class="peer-note">Expand a class to see players within '+radius+' miles. Capture excludes unreported commitments.</p>'+
    '<div class="tablewrap"><table data-own-sort class="local-pivot class-list"><thead><tr><th>Class</th><th>Nearby</th><th>To school</th></tr></thead><tbody>'+
    rows.map(({year,counts:[near,known,got]},i)=>'<tr class="local-pivot-group" data-depth="0"><th scope="row">'+
      (near?'<button type="button" class="row-disclosure" aria-expanded="false" aria-controls="class-'+year+'" data-index="'+i+'">'+year+'</button>':year)+
      '</th><td>'+near+'</td><td>'+got+'</td></tr><tr id="class-'+year+'" hidden><td colspan="3" aria-live="polite"></td></tr>').join('')+'</tbody></table></div>');
  section.onclick=async e=>{
    const btn=e.target.closest('button[data-index]');
    if(!btn)return;
    const {year,counts:[near,known,got]}=rows[+btn.dataset.index];
    const row=btn.closest('tr').nextElementSibling,cell=row.cells[0];
    row.hidden=!row.hidden;
    btn.setAttribute('aria-expanded',String(!row.hidden));
    if(row.hidden||cell.dataset.state)return;
    cell.dataset.state='loading';
    cell.textContent='Loading players…';
    try{
      const list=await requestLocal({school,year,radius,type});
      if(list.length!==near||list.filter(r=>r[1]).length!==known||list.filter(r=>r[1]===school).length!==got)throw Error('Coverage mismatch');
      cell.innerHTML='<div class="local-pair"><strong>Player</strong><strong>Commitment</strong></div>'+
        list.map(([name,team,mi])=>'<div class="local-pair'+(team===school?' captured':'')+'"><span>'+esc(name)+' <small>'+mi+' mi</small></span><span>'+esc(team||'Unreported')+'</span></div>').join('');
      cell.dataset.state='ready';
    }catch{
      delete cell.dataset.state;
      cell.textContent='Player details unavailable. Close and reopen this class to retry.';
    }
  };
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
      <p class="peer-note">Peers use the same class years, threshold and radius across the full dataset. The capture benchmark pools peer destinations and known records inside their circles.</p>
    </section>
    <section aria-labelledby="local-recruit-heading"><h3 id="local-recruit-heading">Local recruit pivot</h3>
    <p>${fmt(target.captured)} of ${fmt(target.known)} known local destinations are ${esc(s.name)} across ${years} ${years===1?'class':'classes'}.</p>
    <label class="local-pivot-picker">Group rows by
      <select id="local-pivot-order">
        <option value="school">Destination → Year</option>
        <option value="year">Year → Destination</option>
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
  if(aggregate){
    const section=$('local-recruit-heading').parentElement;
    localClasses(section,s);
    return;
  }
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
function showPlayers(ps){$('details').innerHTML=`<h2>${esc(ps[0].city)}, ${esc(ps[0].state)}</h2><p>${ps.length} matching recruits at this coordinate</p><ul>${[...ps].sort((a,b)=>b.year-a.year||a.rank-b.rank).map(p=>`<li><a target="_blank" rel="noopener" href="${esc(p.url)}">${esc(p.name)}</a> · ${p.year}<br> ${'247Sports'} · #${p.rank} nationally · ${esc(p.position)} · ${p.rating??'—'}<br>${esc(p.hs)}<br>School: ${esc(p.commit||'Unknown')} · ${p.status}${PeerContext.comparison({value:p.rating,label:'Recruit rating · '+p.year+' · loaded dataset (not all national recruits)',format:fmt,cohorts:[{label:'Same class in loaded dataset',values:players.filter(x=>x.year===p.year).map(x=>x.rating)},{label:p.position+' · same class in loaded dataset',values:players.filter(x=>x.year===p.year&&x.position===p.position).map(x=>x.rating)}]})}</li>`).join('')}</ul>`;}
function hit(x,y){return [...hits].reverse().find(v=>Math.hypot(v.x-x,v.y-y)<12);}
canvas.addEventListener('wheel',e=>{if(document.documentElement.classList.contains('dashboard-embedded')&&!e.ctrlKey&&!e.metaKey)return;e.preventDefault();const r=canvas.getBoundingClientRect();zoom(e.deltaY<0?.35:-.35,e.clientX-r.left,e.clientY-r.top);},{passive:false});
canvas.addEventListener('dblclick',e=>{const r=canvas.getBoundingClientRect();zoom(1,e.clientX-r.left,e.clientY-r.top);});
// Keep native page scrolling outside the map while pointer events handle pan and pinch.
canvas.addEventListener('touchmove',e=>{if(e.cancelable)e.preventDefault();},{passive:false});
canvas.addEventListener('pointerdown',e=>{canvas.setPointerCapture(e.pointerId);lastTouches.set(e.pointerId,{x:e.clientX,y:e.clientY});drag={x:e.clientX,y:e.clientY,cx,cy,moved:lastTouches.size>1};});
canvas.addEventListener('pointermove',e=>{if(lastTouches.has(e.pointerId)){const old=lastTouches.get(e.pointerId);if(lastTouches.size===2){const other=[...lastTouches].find(([id])=>id!==e.pointerId)[1];const d0=Math.hypot(old.x-other.x,old.y-other.y),d1=Math.hypot(e.clientX-other.x,e.clientY-other.y);const r=canvas.getBoundingClientRect();if(d0>0&&d1>0)zoom(Math.log2(d1/d0),(e.clientX+other.x)/2-r.left,(e.clientY+other.y)/2-r.top);drag.moved=true;}else if(drag){let dx=e.clientX-old.x,dy=e.clientY-old.y;if(Math.hypot(e.clientX-drag.x,e.clientY-drag.y)>4)drag.moved=true;cx-=dx/(256*2**z);cy=Math.max(.01,Math.min(.99,cy-dy/(256*2**z)));renderSoon();}lastTouches.set(e.pointerId,{x:e.clientX,y:e.clientY});}else{const r=canvas.getBoundingClientRect(),h=hit(e.clientX-r.left,e.clientY-r.top);$('tooltip').hidden=!h;if(h)$('tooltip').textContent=h.kind==='school'?h.s.name:h.ps[0].city+', '+h.ps[0].state+' · '+h.ps.length+(commitmentMode?' destinations':' recruits');}});
canvas.addEventListener('pointerup',e=>{if(drag&&!drag.moved){const r=canvas.getBoundingClientRect(),h=hit(e.clientX-r.left,e.clientY-r.top);if(h?.kind==='school'){if(!commitmentMode)focusSchool(h.s.name);}else if(h)showPlayers(h.ps);}lastTouches.delete(e.pointerId);if(!lastTouches.size)drag=null;});canvas.addEventListener('pointercancel',e=>{lastTouches.delete(e.pointerId);if(!lastTouches.size)drag=null;else if(drag)drag.moved=true;});canvas.addEventListener('pointerleave',()=>{$('tooltip').hidden=true;});
canvas.addEventListener('keydown',e=>{const moves={ArrowLeft:[-.15,0],ArrowRight:[.15,0],ArrowUp:[0,-.15],ArrowDown:[0,.15]};if(moves[e.key]){e.preventDefault();cx+=moves[e.key][0]*W/(256*2**z);cy+=moves[e.key][1]*H/(256*2**z);renderSoon();}else if(e.key==='+'||e.key==='=')zoom(.5);else if(e.key==='-')zoom(-.5);});
$('plus').onclick=()=>zoom(.6);$('minus').onclick=()=>zoom(-.6);$('reset').onclick=()=>{$('region').value='us';goPreset('us');};$('region').onchange=()=>goPreset($('region').value);$('school').onchange=()=>focusSchool($('school').value);$('school-access').onclick=e=>{const button=e.target.closest('[data-school]');if(button)focusSchool(button.dataset.school);};
for(const id of ['threshold','first','last','bandwidth','radius','inside'])$(id).onchange=readFilters;for(const id of ['schoolMode','points','circles'])$(id).onchange=renderSoon;$('scale').onchange=()=>{lockedPeak=$('scale').value==='lock'?currentPeak:null;renderSoon();};
$('download').onclick=()=>{const fields=['class_year','player_name','national_rank','composite_rating','composite_stars','position','high_school_name','listed_city','listed_state','latitude','longitude','profile_destination','profile_status','ranking_provider','player_url'];const quote=v=>'"'+String(v??'').replaceAll('"','""')+'"';const text=[fields,...filtered.map(p=>[p.year,p.name,p.rank,p.rating,p.stars,p.position,p.hs,p.city,p.state,p.lat,p.lon,p.commit,p.status,"247Sports",p.url])].map(r=>r.map(quote).join(',')).join('\r\n');const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type:'text/csv;charset=utf-8'}));a.download='recruits_'+sf.type+'_'+yearsLabel()+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);$('message').textContent='Exported '+filtered.length+' filtered '+(commitmentMode?'destinations':'recruits')+' (all regions).';};
function saveHash(){const p=new URLSearchParams({t:sf.type,a:sf.first,b:sf.last,z:z.toFixed(2),lon:inverse(cx,cy)[0].toFixed(4),lat:inverse(cx,cy)[1].toFixed(4),r:sf.radius,s:sf.school,i:sf.inside?'1':'0',bw:sf.bandwidth,c:$('schoolMode').value,circles:$('circles').checked?'1':'0',p:$('points').checked?'1':'0',sc:$('scale').value,pk:lockedPeak===null?'':lockedPeak.toFixed(4),view:commitmentMode?'commitments':'recruits',pivot:localPivotOrder==='year'?'year':''});history.replaceState(null,'','#'+p);}
$('reset-filters').onclick=()=>{
  $('search').value='';
  $('scope').value='local';
  if(!aggregate)$('compare').click();
  commitmentMode=false;
  localPivotOrder='school';
  peerGroup='conference';
  showPeerAverage=showPeerRank=true;
  for(const [id,value] of Object.entries({threshold:'200',first:'2007',last:'2026',bandwidth:String(defaultBandwidth),radius:'50',school:'',scale:'auto',schoolMode:'auto',region:defaultRegion})) $(id).value=value;
  $('inside').checked=false;$('points').checked=true;$('circles').checked=true;
  readFilters();goPreset(defaultRegion);
};
$('share').onclick=async()=>{try{await navigator.clipboard.writeText(location.href);$('message').textContent='View link copied.';}catch{window.prompt('Copy view link',location.href);}};
function restore(){let p=new URLSearchParams(location.hash.slice(1));commitmentMode=p.get('view')==='commitments';localPivotOrder=p.get('pivot')==='year'?'year':'school';const opts={threshold:p.get('t'),first:p.get('a'),last:p.get('b'),radius:p.get('r'),school:p.get('s'),bandwidth:p.get('bw'),schoolMode:p.get('c')};for(const [id,value]of Object.entries(opts))if(value!==null&&[...$(id).options].some(o=>o.value===value))$(id).value=value;$('inside').checked=p.get('i')==='1';$('circles').checked=p.get('circles')!=='0';if(p.has('p'))$('points').checked=p.get('p')==='1';if(p.has('z')&&p.has('lon')&&p.has('lat')&&[p.get('z'),p.get('lon'),p.get('lat')].every(v=>Number.isFinite(+v))){z=Math.max(2,Math.min(11,+p.get('z')));[cx,cy]=world(+p.get('lon'),+p.get('lat'));}else{$('region').value=defaultRegion;goPreset(defaultRegion);}}
const updateComparison=(()=>{
const S=D.schools, P=D.players, $=id=>document.getElementById(id),esc=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;'), rad=Math.PI/180
const statusByRow=new Map(P.map((p,i)=>[p,players[i].status]));
const dist=(lat,lon,u,v)=>distance({lat,lon},{lat:u,lon:v})
const pct=(a,b)=>b?(100*a/b).toFixed(1)+'%':'—'
for(let p of P)p.ds=p[9]==null?[]:S.map(s=>dist(p[9],p[10],s.lat,s.lon))
let tab='compare',order=2,dir=-1,rows,head,pool,geo,idx,miles,team,metrics
function update(){
idx=S.findIndex(s=>s.name==($('school').value||'Maryland'));team=S[idx];miles=+$('radius').value
let cutoff=+$('threshold').value,years=Array.from({length:17},(_,i)=>2010+i).filter(y=>y>=+$('first').value&&y<=+$('last').value&&y!==2015)
pool=P.filter(p=>years.includes(p[0])&&p[2]<=cutoff);geo=pool.filter(p=>p.ds.length)
for(let p of geo)p.n=p.ds.filter(d=>d<=miles).length
metrics=S.map((s,i)=>{
let local=geo.filter(p=>miles>0&&p.ds[i]<=miles),known=local.filter(p=>p[11]),got=known.filter(p=>p[11]==s.name),away=geo.filter(p=>p[11]==s.name).map(p=>p.ds[i]).sort((a,b)=>a-b),n=away.length
return [s.name,s.conference,local.length,+local.reduce((v,p)=>v+1/p.n,0).toFixed(2),known.length,got.length,known.length?+(100*got.length/known.length).toFixed(1):null,n,n?Math.round((away[Math.floor(n/2)]+away[Math.floor((n-1)/2)])/2):null]})
let [, ,supply,adj,known,got,share,total,med]=metrics[idx]
$('sample').textContent=pool.length+' of '+(years.length*cutoff)+' ranks recovered · '+geo.length+' located · '+pool.filter(p=>p[11]).length+' profile schools · 2015 excluded'
$('title').textContent=team.name+' · '+miles+' miles'
$('caption').textContent=known+' known destinations · '+(supply-known)+' unknown'
let counts=new Map()
for(let p of geo)if(miles>0&&p.ds[idx]<=miles&&p[11])counts.set(p[11],(counts.get(p[11])||0)+1)
$('local').innerHTML='<table>'+[...counts].sort((a,b)=>b[1]-a[1]).map(([s,n])=>'<tr><td class=bar style="--w:'+100*n/known+'%">'+esc(s)+'</td><td>'+n+'</td><td>'+pct(n,known)+'</td></tr>').join('')+'</table>'
$('reach').textContent=team.name+' · '+total+' located recruits nationwide. Median distance to campus '+(med==null?'unavailable':med+' mi')+'.'
let common=S.map((s,i)=>[s.name,geo.filter(p=>miles>0&&p.ds[idx]<=miles&&p.ds[i]<=miles).length]).filter(([n,v])=>n!=team.name&&v).sort((a,b)=>b[1]-a[1])
$('overlap').innerHTML=common.length?'<table>'+common.map(([n,v])=>'<tr><td><button data-campus="'+esc(n)+'">'+esc(n)+'</button></td><td>'+v+'</td><td>'+pct(v,supply)+'</td></tr>').join('')+'</table>':'No overlap in this sample.'
$('overlap').onclick=e=>{if(e.target.dataset.campus){focusSchool(e.target.dataset.campus)}}
table()
}
function table(){
let query=$('search').value.trim().toLowerCase(),scope=$('scope').value
for(let k of ['players','states','compare'])$(k).setAttribute('aria-pressed',tab==k)
$('scope').hidden=tab!='players'
$('search').placeholder=tab=='players'?'Player, city or destination':tab=='states'?'State abbreviation':'Campus or conference'
if(tab=='compare'){
head=['Campus','Conference','Nearby','Shared','To school','Share %','Located recruits','Median mi']
rows=metrics.map(([campus,conference,near,shared,known,...rest])=>[campus,conference,near,shared,...rest])
$('hint').textContent='Select a campus to move the map. Shared supply divides each recruit among campuses in range. Share excludes unknown destinations.'
}else if(tab=='players'){
head=['Prospect','Class','Rank','Listed city','State','Miles','School','Profile status','Source']
rows=pool.filter(p=>scope=='all'||(scope=='team'?p[11]==team.name:miles>0&&p.ds[idx]<=miles)).map(p=>[p[1],p[0],p[2],p[7],p[8],p.ds.length?Math.round(p.ds[idx]):null,p[11],statusByRow.get(p),p[12]||p[14]])
$('hint').textContent='Distance from '+team.name+' · A blank destination is unverified. All prospects includes missing locations.'
}else{
head=['State','Ranked','Located','Known','To '+team.name]
let a=new Map();for(let p of pool){let s=p[8]||'Unknown';if(!a.has(s))a.set(s,[s,0,0,0,0]);let r=a.get(s);r[1]++;r[2]+=+!!p.ds.length;r[3]+=+!!p[11];r[4]+=+(p[11]==team.name)}
rows=[...a.values()];$('hint').textContent='Listed origin, including prospects without coordinates. No radius restriction.'}
rows=rows.filter(r=>r.slice(0,tab=='players'?8:r.length).join(' ').toLowerCase().includes(query)).sort((a,b)=>{let x=a[order],y=b[order];return x==null||y==null?(x==null)-(y==null):dir*(typeof x=='string'?x.localeCompare(y):x-y)})
$('grid').innerHTML='<table data-own-sort><thead><tr>'+head.map((s,i)=>tab=='players'&&i==8?'':'<th><button data-sort="'+i+'">'+esc(s)+(i==order?(dir>0?' ↑':' ↓'):'')+'</button></th>').join('')+'</tr></thead><tbody>'+rows.map((r,i)=>'<tr class="'+(r[0]==team.name?'active':'')+'">'+r.map((a,j)=>tab=='players'&&j==8?'':'<td>'+(j==0&&tab=='compare'?'<button data-team="'+i+'">'+esc(a)+'</button>':j==0&&tab=='players'&&/^https:/.test(r[8])?'<a target="_blank" rel="noopener" href="'+esc(r[8])+'">'+esc(a)+'</a>':esc(a??'—'))+'</td>').join('')+'</tr>').join('')+'</tbody></table>'+(!rows.length?'No matching records.':'')
}
$('grid').onclick=e=>{let {sort,team}=e.target.dataset;if(sort!=null){dir=order==+sort?-dir:+sort? -1:1;order=+sort;table()}if(team!=null){focusSchool(rows[team][0]);$('map').scrollIntoView({block:'center'})}}
$('scope').onchange=$('search').oninput=table
for(let t of ['compare','players','states'])$(t).onclick=()=>{tab=t;order=t=='states'?1:2;dir=t=='players'?1:-1;$('search').value='';table()}
$('csv').onclick=()=>{let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([[head,...rows].map(r=>r.map(v=>'"'+String(v??'').replaceAll('"','""')+'"').join(',')).join('\r\n')],{type:'text/csv'}));a.download='basketball-'+tab+'-'+team.name+'-'+$('first').value+'-'+$('last').value+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)}
return update
})();
const savedScale=new URLSearchParams(location.hash.slice(1));restore();readFilters();if(savedScale.get('sc')==='lock'&&+savedScale.get('pk')>0){lockedPeak=+savedScale.get('pk');$('scale').value='lock';}new ResizeObserver(resize).observe(canvas);window.addEventListener('hashchange',()=>{restore();readFilters();});
})();
