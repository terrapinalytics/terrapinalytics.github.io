'use strict';
const $=id=>document.getElementById(id), esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const labels={kenpom_25yr:'25-year adjusted efficiency',kenpom_10yr:'10-year adjusted efficiency',deep_tournament_success:'Deep tournament runs',tournament_bid_rate:'Tournament bid rate',revenue:'Basketball revenue',roster_budget:'Roster budget estimate',historical_attendance:'Historical attendance',arena_utilization:'Arena utilization',top100_recruiting:'Top-100 high school',top50_premium:'Top-50 premium',geographic_market:'Recruiting market',portal:'Top-100 transfers',salary:'Head coach compensation'};
const groupLabels={performance:'Performance',resources:'Resources',fans:'Fan support',talent:'Talent acquisition'};
const {groups,rankAll,tierEnds,tierLabel}=CBBModel;
let data,weights,rows,view='rankings',salaryOn=false,selected=['Maryland','Michigan State','Illinois','Indiana'],extra=new Set(),school='Maryland';
const fmt=(v,d=1)=>v==null?'—':Number(v).toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d});
const money=v=>v==null?'—':'$'+fmt(v/1e6,2)+'M';
const percent=v=>v==null?'—':fmt(v*100,1)+'%';
const range=(lo,hi,d=0)=>lo==null||hi==null?'—':Math.abs(lo-hi)<1e-7?fmt(lo,d):fmt(lo,d)+'–'+fmt(hi,d);
const byName=(a,b)=>a.school.localeCompare(b.school);
const safeUrl=v=>typeof v==='string'&&/^https:\/\//i.test(v)?esc(v):null;
const link=(url,label='Source')=>safeUrl(url)?'<a class="source-link" href="'+safeUrl(url)+'" target="_blank" rel="noopener">'+esc(label)+'</a>':'—';
const logo=s=>window.TeamLogos?.label(s)||esc(s);
const schoolLink=s=>'<button class="school-link" data-school="'+esc(s)+'">'+logo(s)+'</button>';
function groupTotal(k){return groups[k].reduce((n,m)=>n+(m==='salary'&&!salaryOn?0:weights[m]),0)}
function effectiveTotal(){return Object.keys(groups).reduce((n,k)=>n+groupTotal(k),0)}
function rankText(a){return !salaryOn ? '#'+a.rank : range(a.best,a.worst)}
function tierText(a){return a.tierBest===a.tierWorst?'Tier '+a.tierBest:'Tiers '+a.tierBest+'–'+a.tierWorst}
function tierBadge(a){return '<span class="job-tier '+(a.tierBest===a.tierWorst?'t'+a.tierBest:'tier-range')+'">'+tierText(a)+'</span>'}
function bar(v,avg=50){
 if(v==null)return '<span class="neutral">—</span>';
 return '<div class="bar-wrap"><div class="bar-value"><strong>'+fmt(v)+'</strong></div><div class="bar-track"><div class="bar-fill" style="width:'+Math.max(0,Math.min(100,v))+'%;--bar:'+(v>=75?'#38835e':v>=50?'#788e9b':v>=25?'#b88a50':'#b05949')+'"></div><i class="bar-marker" style="left:'+avg+'%"></i></div></div>';
}
function scoreCell(a){return salaryOn?range(a.low,a.high,1):fmt(a.point)}
function groupCell(a,k){let g=a.groups[k];if(!g||g.low==null)return '—';return g.point==null?range(g.low,g.high,1):bar(g.point,average(x=>x.groups[k]?.point))}
function average(f){let a=rows.map(f).filter(v=>v!=null&&Number.isFinite(v));return a.length?a.reduce((x,y)=>x+y,0)/a.length:50}
function renderWeights(){
 $('weight-controls').innerHTML='<div class="weight-grid">'+Object.entries(groups).map(([group,keys])=>'<div class="weight-group"><h3>'+groupLabels[group]+'</h3><label class="category-total">Category weight<input type="number" min="0" max="100" step="1" data-group="'+group+'" value="'+fmt(groupTotal(group),1)+'" aria-label="'+groupLabels[group]+' weight"></label>'+keys.map(k=>'<label>'+esc(labels[k])+'<input type="number" step="1" min="0" max="100" value="'+fmt(weights[k],1)+'" data-weight="'+k+'" aria-label="'+labels[k]+' weight" '+(k==='salary'&&!salaryOn?'disabled':'')+'></label>').join('')+'</div>').join('')+'</div>';
 $('weight-total').textContent='Active nominal weight: '+fmt(effectiveTotal(),1)+' points. Each score is normalized to 100 across the same active weights.';
}
function changeWeights(e){
 let el=e.target;if(el.type!=='number')return;let v=Number(el.value);
 if(el.value===''||!Number.isFinite(v)||v<0||v>100){renderWeights();return}
 let prev={...weights};
 if(el.dataset.weight)weights[el.dataset.weight]=v;
 else if(el.dataset.group){let group=el.dataset.group,keys=groups[group].filter(k=>k!=='salary'||salaryOn),total=groupTotal(group);for(let k of keys)weights[k]=total?weights[k]*v/total:v/keys.length;}
 if(effectiveTotal()<=0){weights=prev;alert('Keep at least one active weight above zero.')}
 renderWeights();refresh();
}
function switchView(next){view=next;for(let v of ['rankings','compare','evidence'])$(v).hidden=v!==view;document.querySelectorAll('[data-view]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.view===view)));renderView();}
function renderView(){if(view==='rankings')renderRankings();if(view==='compare')renderCompare();if(view==='evidence')renderEvidence();}
function refresh(){
 rows=rankAll(data.schools,weights,salaryOn);
 const a=rows.find(a=>a.school==='Maryland');
 $('md-rank').textContent=rankText(a)+(salaryOn?'':' / 79');
 $('md-score').textContent=scoreCell(a);
 $('md-tier').textContent=tierText(a);
 $('md-rank-note').textContent=salaryOn?'Conditional rank interval · 79 programs':(JSON.stringify(weights)===JSON.stringify(data.weights)?'Baseline weighting sensitivity: '+range(a.benchmark.weightLow,a.benchmark.weightHigh):'Custom active weights');
 $('salary-note').textContent=salaryOn?'All 79 schools remain in the comparison. Six have fewer than seven seasons of pay evidence; their missing salary contributions are bounded from 0 to 100, not imputed. Rank intervals also include modeled arena capacity bounds.':'Coach pay excluded uniformly. The remaining 90 default points are normalized to 100. Arena utilization and portal ratings remain provisional.';
 renderView();
}
function renderRankings(){
 let list=rows.filter(a=>(!$('tier').value||a.tierBest<=Number($('tier').value)&&a.tierWorst>=Number($('tier').value))&&(!$('conference').value||a.conference===$('conference').value)&&a.school.toLowerCase().includes($('search').value.trim().toLowerCase()));
 let sort=$('sort').value;
 list.sort((a,b)=>sort==='name'?byName(a,b):sort==='overall'?(salaryOn?a.best-b.best||a.worst-b.worst:a.rank-b.rank)||byName(a,b):((b.groups[sort]?.low??-1)-(a.groups[sort]?.low??-1))||byName(a,b));
 let keys=[...extra],heads='<th>Rank'+(salaryOn?' range':'')+'</th><th class="school">School</th><th>Job tier</th><th>Overall'+(salaryOn?' range':'')+'</th>'+Object.values(groupLabels).map(n=>'<th>'+n+'</th>').join('')+keys.map(k=>'<th>'+esc(labels[k])+'</th>').join('')+'<th>Pay years</th>';
 let body=list.map(a=>'<tr class="'+(a.school==='Maryland'?'md':'')+'"><td class="rank">'+rankText(a)+'</td><td class="school">'+schoolLink(a.school)+'<span class="conf"> '+esc(a.conference)+'</span></td><td>'+tierBadge(a)+'</td><td class="score">'+scoreCell(a)+'</td>'+Object.keys(groups).map(k=>'<td>'+groupCell(a,k)+'</td>').join('')+keys.map(k=>'<td>'+bar(a.metrics[k],average(x=>x.metrics[k]))+'</td>').join('')+'<td class="'+(a.salaryYears<7?'warn':'')+'">'+a.salaryYears+'/10</td></tr>').join('');
 $('ranking-table').innerHTML='<thead><tr>'+heads+'</tr></thead><tbody>'+(body||'<tr><td class="empty" colspan="'+(9+keys.length)+'">No matching schools</td></tr>')+'</tbody>';
 $('table-footer').textContent=list.length+' of '+rows.length+' schools · ranks retain the full P4+1 cohort.'+(salaryOn?' Tier filtering includes any overlapping possible tier. Interval sorting uses the best possible rank first; category sorts use the lower bound.':'');
}
function renderCompare(){
 let list=selected.filter(Boolean).map(s=>rows.find(a=>a.school===s)).filter(Boolean);
 let tr=(label,fn,cls='')=>'<tr class="'+cls+'"><td>'+esc(label)+'</td>'+list.map(a=>'<td>'+fn(a)+'</td>').join('')+'</tr>';
 let content=tr('Overall rank',a=>rankText(a),'group-row')+tr('Job tier',tierBadge,'group-row')+tr('Overall score',scoreCell,'group-row');
 for(let [g,keys] of Object.entries(groups)){
  content+=tr(groupLabels[g],a=>groupCell(a,g),'group-row');
  for(let k of keys)content+=tr(labels[k]+(k==='salary'&&!salaryOn?' (diagnostic)':''),a=>bar(a.metrics[k],average(x=>x.metrics[k])));
 }
 content+=tr('Average real basketball revenue',a=>money(a.summary.revenue))+tr('Average home attendance',a=>fmt(a.summary.attendance,0))+tr('Top-100 commits per class',a=>fmt(a.summary.top100,2))+tr('Nominal arena utilization',a=>percent(a.arenaLow)+'–'+percent(a.arenaHigh))+tr('Coach pay years available',a=>a.salaryYears+'/10')+tr('Portal rating coverage',a=>percent(a.summary.portalCoverage));
 $('compare-table').innerHTML='<thead><tr><th>Metric</th>'+list.map(a=>'<th>'+schoolLink(a.school)+'</th>').join('')+'</tr></thead><tbody>'+content+'</tbody>';
}
function renderEvidence(){
 let a=rows.find(a=>a.school===school),kind=$('evidence-kind').value;
 let card=(label,v)=>'<div><span>'+esc(label)+'</span><strong>'+esc(v)+'</strong></div>';
 $('evidence-summary').innerHTML='<div class="evidence-card">'+card('Overall rank',rankText(a))+card('Job tier',tierText(a))+card('Revenue years in model',a.summary.revenueYears+'/5')+card('Attendance years in model',a.summary.attendanceYears+'/8')+card('Pay years available',a.salaryYears+'/10')+'</div>';
 let headers,format,note;
 if(kind==='history'){
  headers=['Season end / FY','NCAA bid','Sweet 16','Final Four','Champion','Revenue (2025 $)','Expense (2025 $)','Home attendance/game','EADA source','NCAA source'];
  format=h=>[h.year,h.bid==null?'—':h.bid?'Yes':'No',h.sweet16==null?'—':h.sweet16?'Yes':'No',h.final4==null?'—':h.final4?'Yes':'No',h.champion==null?'—':h.champion?'Yes':'No',money(h.revenue),money(h.expense),fmt(h.attendance,0),link(h.revenueSource),link(h.attendanceSource)];
  note='Historical public financial and attendance observations, alongside NCAA tournament outcomes. Fiscal years and basketball season end years are aligned, not identical periods. 2020 NCAA tournament canceled; the ranking uses 2002–26 performance, FY2019 and FY2022–25 revenue, and eight available attendance seasons ending 2017–26. Efficiency source is credited in methodology; only calculated multi-year scores are shown.';
 }else if(kind==='recruiting'){
  headers=['Class year','Top-100 commits','Top-50 commits','Adjusted market ≤100 mi','Adjusted market ≤250 mi','Top-100 portal','Portal rated share'];
  format=h=>[h.year,fmt(h.top100,0),fmt(h.top50,0),fmt(h.market100,2),fmt(h.market250,2),fmt(h.portalTop100,0),percent(h.portalRated)];
  note='School-class aggregates from CollegeBasketballData. Commitment is not confirmed enrollment; market supply accounts for nearby cohort campuses. Ranking uses 2012–26 high-school classes and 2022–26 portal records; earlier portal years unavailable.';
 }else if(kind==='salaryHistory'){
  headers=['Season end','Observed-peer percentile','Compensation basis','Source'];
  format=h=>[h.year,fmt(h.percentile),esc(h.basis),link(h.source)];
  note='2017–26 coverage. Annual percentiles use reporting schools only. Actual tax-reportable compensation and scheduled contract compensation are not interchangeable. A minimum seven seasons is required for the optional model adjustment.';
 }else{
  headers=['Season end','Nominal utilization low','Nominal utilization high','Denominator treatment'];
  format=h=>[h.year,percent(h.low),percent(h.high),esc(h.method??'Unavailable')];
  note='NCAA reported crowd totals divided by modeled venue seating capacity. Bounds can exceed 100% due to standing admission or capacity definition. Some seasons are conditional; 2021 and 2024 not included.';
 }
 $('evidence-table').innerHTML='<thead><tr>'+headers.map(h=>'<th>'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+(a[kind].slice().sort((x,y)=>y.year-x.year).map(h=>'<tr>'+format(h).map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')||'<tr><td class="empty" colspan="'+headers.length+'">No comparable observations recovered.</td></tr>')+'</tbody>';
 $('evidence-note').textContent=note;
}
async function init(){
 try{
 const response=await fetch('data.packed.txt');if(!response.ok)throw Error('Data file could not be retrieved.');
 const bytes=Uint8Array.from(atob((await response.text()).trim()),c=>c.charCodeAt(0));
 data=JSON.parse(await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).text());
 if(data.schools.length!==79)throw Error('Incomplete data snapshot.');
 weights={...data.weights};
 $('coverage').textContent='79 P4+1 programs · research as of '+new Date(data.asOf+'T12:00:00').toLocaleDateString('en-US',{year:'numeric',month:'long',day:'numeric'})+' · completed seasons through '+data.seasonEnd;
 const opts=data.schools.slice().sort(byName).map(a=>'<option value="'+esc(a.school)+'">'+esc(a.school)+'</option>').join('');
 $('tier').insertAdjacentHTML('beforeend',tierEnds.map((_,i)=>'<option value="'+(i+1)+'">'+tierLabel(i+1)+'</option>').join(''));
 $('conference').insertAdjacentHTML('beforeend',[...new Set(data.schools.map(a=>a.conference))].sort().map(c=>'<option>'+esc(c)+'</option>').join(''));
 $('evidence-school').innerHTML=opts;$('evidence-school').value=school;
 $('compare-selects').innerHTML=selected.map((s,i)=>'<label>School '+(i+1)+'<select data-compare="'+i+'">'+(i>1?'<option value="">None</option>':'')+opts+'</select></label>').join('');
 document.querySelectorAll('[data-compare]').forEach(x=>{x.value=selected[Number(x.dataset.compare)];x.addEventListener('change',()=>{let idx=Number(x.dataset.compare);if(x.value&&selected.some((v,i)=>i!==idx&&v===x.value)){x.value=selected[idx];alert('Choose a different school.');return}selected[idx]=x.value;renderCompare()})});
 $('metric-toggles').innerHTML=Object.entries(labels).map(([k,v])=>'<label><input type="checkbox" data-metric="'+k+'">'+esc(v)+'</label>').join('');
 $('metric-toggles').addEventListener('change',e=>{let k=e.target.dataset.metric;if(k){e.target.checked?extra.add(k):extra.delete(k);renderRankings()}});
 $('weight-controls').addEventListener('change',changeWeights);
 $('salary').addEventListener('change',e=>{salaryOn=e.target.checked;if(effectiveTotal()<=0){weights={...data.weights}}renderWeights();refresh()});
 $('reset').addEventListener('click',()=>{weights={...data.weights};salaryOn=false;$('salary').checked=false;renderWeights();refresh()});
 document.querySelectorAll('[data-view]').forEach(b=>b.addEventListener('click',()=>switchView(b.dataset.view)));
 $('search').addEventListener('input',renderRankings);$('conference').addEventListener('change',renderRankings);$('sort').addEventListener('change',renderRankings);$('tier').addEventListener('change',renderRankings);
 $('evidence-school').addEventListener('change',e=>{school=e.target.value;renderEvidence()});$('evidence-kind').addEventListener('change',renderEvidence);
 $('app').addEventListener('click',e=>{let b=e.target.closest('button[data-school]');if(b){school=b.dataset.school;$('evidence-school').value=school;switchView('evidence')}});
 const observed=data.schools.reduce((n,s)=>n+s.salaryYears,0);
 $('methodology-pay').textContent=observed+'/790 compensation school-seasons observed; '+data.schools.filter(s=>s.salaryYears>=7).length+'/79 meet the seven-season threshold. Tax and contract pay are provisional; no missing salary is treated as zero.';
 renderWeights();refresh();$('app').hidden=false;$('status').hidden=true;
 }catch(err){$('status').textContent='Unable to load the dashboard: '+err.message;$('status').classList.add('error');console.error(err)}
}
init();
