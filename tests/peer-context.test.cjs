const assert=require('assert'),fs=require('fs'),vm=require('vm'),zlib=require('zlib');
const pc=require('../assets/peer-context.js');
const {foulKinds:kinds,foulNames:names,sumCounts,reconcileGameTypes}=require('../assets/fouls/foul-types.mjs');
const {peerBar}=require('../assets/fouls/peer-bar.mjs');
const foulContext={kinds,names,sumCounts,reconcileGameTypes,peerBar};
const foulDashboard=fs.readFileSync('assets/fouls/dashboard.js','utf8')
  .replace(/^import .*\n/gm,'').split("document.querySelectorAll('[data-view]').forEach(b=>b.onclick")[0];
const dashboardOptions=fs.readFileSync('assets/dashboard-options.js','utf8');
const stats=pc.stats(20,[10,20,20,30,40,null,'',undefined,'bad']);
assert.equal(stats.n,5);assert.equal(stats.mean,24);assert.equal(stats.median,20);assert.equal(stats.rank,3);assert.equal(stats.percentile,37.5);assert.equal(pc.stats(20,[10,20,20,30,40],true).rank,2);
assert.equal(pc.stats(1,[1,2]).rank,null);assert.equal(pc.stats(0,[0,1,2,3,4]).percentile,0);assert.equal(pc.stats(4,[0,1,2,3,4]).percentile,100);
assert(pc.comparison({value:1,cohorts:[{label:'Small',values:[1,2]}]}).includes('<td>—</td>'));
assert(pc.comparison({value:null,cohorts:[]}).includes('selected value is missing'));
const els=new Proxy({}, {get:(o,k)=>o[k]??(o[k]={value:'',innerHTML:'',textContent:'',hidden:false,options:[{}],selectedOptions:[{textContent:'Blue chips'}],setAttribute(){},scrollIntoView(){},addEventListener(){}})});
function ctx(){return {console,PeerContext:pc,TeamLogos:{label:name=>name},document:{getElementById:k=>els[k],querySelectorAll:()=>[]},window:{},setTimeout(){}};}
// Real financial source/year filtering, retaining zero and source separation.
let f=fs.readFileSync('assets/finance/dashboard.js','utf8').split('loadData().then')[0],c=ctx();vm.createContext(c);vm.runInContext(dashboardOptions,c);vm.runInContext(f,c);
const finance=JSON.parse(zlib.gunzipSync(Buffer.from(fs.readFileSync('assets/finance/data.packed.txt','utf8'),'base64'))).records;
vm.runInContext('DATA='+JSON.stringify(finance),c);
els.source.value='EADA';els.metric.value='fbrev';els.year.value='2024';els.window.value='1';els.dollars.value='nominal';els.conference.value='';els.school.value='Maryland';vm.runInContext('view="trend";render()',c);assert(els['trend-headline'].innerHTML.includes('FY2024'));assert(els.legend.innerHTML.includes('Power Four average'));
els.source.value='NCAA';els.metric.value='fees';els.year.value='2025';els.school.value='Texas';
vm.runInContext('comparisonSchools=["California"];render()',c);
assert(els.legend.innerHTML.includes('border-color:#bf5700'));
assert(els.legend.innerHTML.includes('border-color:#003262'));
assert(els.rows.innerHTML.includes('FY2005'));
assert(els.rows.innerHTML.includes('FY2025'));
assert.equal((els.rows.innerHTML.match(/<tr>/g)||[]).length,42);
assert(els.rows.innerHTML.includes('California') && els.rows.innerHTML.includes('target="_blank"'));
// Real current player data and positional joins, search-independent cohort.
c={...ctx(),...foulContext};vm.createContext(c);vm.runInContext(dashboardOptions,c);vm.runInContext(foulDashboard,c);
const games=JSON.parse(zlib.gunzipSync(fs.readFileSync('assets/fouls/games-2027.json.gz'))),players=JSON.parse(zlib.gunzipSync(fs.readFileSync('assets/fouls/players-2027.json.gz'))),positions=JSON.parse(fs.readFileSync('assets/fouls/player-positions-2027.json')).positions;
vm.runInContext('games='+JSON.stringify(games)+';players='+JSON.stringify(players)+';playerPositions='+JSON.stringify(positions)+';state.view="players";rows=aggregate(getRecords());state.entity=rows.find(x=>playerPositions[x.id]&&x.p>=100&&x.n>=3).id;renderProfile();',c);
assert(els['mix-peer'].innerHTML.includes('position'));
assert(els.mix.innerHTML.includes('100 tracked possessions'));
assert(els.mix.innerHTML.includes('%ile'));
const before=els.mix.innerHTML;vm.runInContext('state.search="Nobody";renderProfile()',c);assert.equal(els.mix.innerHTML,before);
// Historical single-player coverage cannot yield player percentiles.
vm.runInContext('state.year=2024;playerPositions={};rows=[rows.find(x=>x.id===state.entity)];renderProfile()',c);
assert(els.mix.innerHTML.includes('Percentile unavailable'));
// Both team roles and referee profiles show rates and percentiles.
for(const [view,role] of [['teams','committed'],['teams','drawn'],['refs','committed']]){
 c.view=view;c.role=role;
 vm.runInContext('games=games.map(reconcileGameTypes);state.view=view;state.mixRole=role;rows=aggregate(getRecords());state.entity=rows.find(x=>eligiblePossessions(x.records.filter(r=>r.g.clean).reduce((sum,r)=>sum+r.p,0))).id;renderProfile()',c);
 assert(els.mixlabel.textContent.includes('per 100 possessions'));
 assert.equal((els.mix.innerHTML.match(/%ile/g)||[]).length,4);
}
// Program detail actual metric cohorts use all 137 programs, independent of UI filters.
const rankings=JSON.parse(fs.readFileSync('assets/coaching/rankings.json'));const merged=rankings.programs.map(p=>({...rankings.panel.find(x=>x.school===p.school),...p}));assert.equal(merged.length,137);const md=merged.find(x=>x.school==='Maryland'),p4=merged.filter(x=>x.p4_2026==='True');assert(p4.length>60);assert(pc.stats(md.eada_football_expenses_mean_FY2022_2024_2025usd,p4.map(x=>x.eada_football_expenses_mean_FY2022_2024_2025usd)).n>60);
// Recruiting school peers use the full class pool, not the spatial viewport/crop.
f=fs.readFileSync('assets/recruiting/dashboard.js','utf8');
const sourceBetween=(start,end)=>f.slice(f.indexOf(start),f.indexOf(end));
c=ctx();
vm.createContext(c);
vm.runInContext(fs.readFileSync('assets/recruiting/data.js','utf8'),c);
vm.runInContext(`
  const schools=window.RECRUIT_DATA.schools;
  const accessPool=window.RECRUIT_DATA.players
    .filter(v=>v[0]>=2025&&v[4]>=4&&Number.isFinite(v[9])&&Number.isFinite(v[10]))
    .map(v=>({year:v[0],name:v[1],rank:v[2],rating:v[3],stars:v[4],position:v[5],
      hs:v[6],city:v[7],state:v[8],lat:v[9],lon:v[10],commit:v[11],url:v[12]}));
  const sf={first:2025,last:2026,type:'blue',radius:100};
  const years=2,localPivotOrder='school',statCache=new Map();
  let peerGroup='conference',showPeerAverage=true,showPeerRank=true;
  let tableKey=null,selected=null;
  const campusVisible=()=>true;
  const $=id=>document.getElementById(id);
  $('local-recruit-list').querySelector=()=>({});
  const esc=String,fmt=v=>Number(v).toFixed(1),yearsLabel=()=>'2025–2026';
  const R=3958.7613,rad=Math.PI/180;
  ${sourceBetween('function distance(','function circle(')}
  ${sourceBetween('function schoolStats(','function renderSoon(')}
  ${sourceBetween('function captureText(','function render(){')}
  ${sourceBetween('function localPivotGroups(','function showPlayers(')}
  showSchool(schools.find(s=>s.name==='Maryland'));
  table();
`,c);
assert(els.details.innerHTML.includes('Peer comparison'));
assert(els['recruit-peer-chart'].innerHTML.includes('Capture rate'));
assert(els['recruit-peer-chart'].innerHTML.includes('Peer avg'));
assert(els['recruit-peer-chart'].innerHTML.includes('%ile'));
assert.equal(els['local-pivot-order'].value,'school');
assert(els['local-recruit-list'].innerHTML.includes('Grand total'));
assert(els.schoolRows.innerHTML.includes('%'));
assert.equal((els.schoolRows.innerHTML.match(/<tr>/g)||[]).length,vm.runInContext('schools.length',c));
assert(els['local-recruit-list'].innerHTML.includes('<th scope="col">Capture</th>'));
vm.runInContext(`
  const examplePool=Array.from({length:100},(_,i)=>({
    year:2026,commit:i===0?'One percent':i<3?'Two percent':'Maryland'
  }));
  renderLocalPivot($('local-recruit-list'),examplePool,'Maryland','school');
`,c);
assert(els['local-recruit-list'].innerHTML.includes('97.0%'));
assert(els['local-recruit-list'].innerHTML.includes('Show more · 1 at 1% or lower'));
assert(!els['local-recruit-list'].innerHTML.includes('One percent'));
els['recruit-peer-average'].checked=false;
els['recruit-peer-average'].onchange();
assert(!els['recruit-peer-chart'].innerHTML.includes('Peer avg'));
console.log('Passed statistics, missing/zero/ties, real finance source/year, positional foul cohorts, sample limits, search stability, P4 inputs and recruiting context.');

// All seven published seasons reconcile before foul-type filters are applied.
const normalizedFouls = fs.readdirSync('assets/fouls').filter(name => /^games-\d{4}\.json\.gz$/.test(name));
const reconcile = reconcileGameTypes;
const sum = counts => counts.reduce((total, count) => total + count, 0);
let normalizedCount = 0;
for (const filename of normalizedFouls) {
  const sourceGames = JSON.parse(zlib.gunzipSync(fs.readFileSync('assets/fouls/' + filename)));
  for (const game of sourceGames) {
    const normalized = reconcile(game);
    assert.equal(normalized.clean, game.clean, game.id);
    assert.equal(normalized.hf, game.hf);
    assert.equal(normalized.af, game.af);
    if (normalized.clean) {
      assert.equal(sum(normalized.ht), game.hf, game.id);
      assert.equal(sum(normalized.at), game.af, game.id);
    }
    if (normalized !== game) normalizedCount++;
  }
}
assert(normalizedCount > 0, 'The snapshot includes a box score that excludes technicals');

const ncaaRows = finance.filter(record => record.a === 'NCAA');
const g6 = new Set(['American','C-USA','MAC','Mountain West','Pac-12','Sun Belt']);
for (const [source, reporting] of [['NCAA',64],['EADA',66]]) {
  const rows = finance.filter(r => r.a === source && r.y === 2025 && g6.has(r.c));
  assert.equal(new Set(rows.map(r => r.s)).size, 69);
  assert.equal(rows.filter(r => r.exp != null).length, reporting);
}
assert.equal(ncaaRows.filter(r => r.y === 2005 && g6.has(r.c) && r.exp != null).length, 59);
const flagged = ncaaRows.filter(record => record.fbexpFlagged);
assert.equal(flagged.length, 9);
assert(flagged.every(record => record.y === 2012 && record.fbexp == null));

// Distance bands are exclusive, and location gaps still count toward class share.
const recruitingSource = fs.readFileSync('assets/recruiting/dashboard.js', 'utf8');
const commitmentModel = recruitingSource.slice(
  recruitingSource.indexOf('const commitmentBands'), recruitingSource.indexOf('function showCommitments'));
const example = [
  {xy: true, miles: 100, commit: 'Maryland'},
  {xy: true, miles: 100.01, commit: 'Maryland'},
  {xy: true, miles: 250, commit: 'Virginia'},
  {xy: true, miles: 250.01, commit: 'Maryland'},
  {xy: false, commit: 'Maryland'}
];
const bandCounts = vm.runInNewContext(
  commitmentModel + '\nObject.values(commitmentBreakdown(example, {name: "Maryland"})).map(b => [b.eligible, b.commits.length]);',
  {example, distance: player => player.miles});
assert.equal(JSON.stringify(bandCounts), '[[1,1],[2,1],[1,1],[1,1]]');
