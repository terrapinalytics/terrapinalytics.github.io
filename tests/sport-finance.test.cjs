const assert=require('node:assert/strict'), fs=require('node:fs'), vm=require('node:vm'), zlib=require('node:zlib');
const root=__dirname+'/../assets/', decode=name=>JSON.parse(zlib.gunzipSync(Buffer.from(fs.readFileSync(root+'finance/'+name,'utf8'),'base64')));
const els=new Proxy({}, {get:(o,k)=>o[k]??(o[k]={value:'',innerHTML:'',textContent:'',hidden:false,options:[{}],selectedOptions:[{}],setAttribute(){},scrollIntoView(){},addEventListener(){}})});
const context={console,PeerContext:require(root+'peer-context.js'),TeamLogos:{label:name=>name},document:{getElementById:k=>els[k],querySelectorAll:()=>[]},window:{},setTimeout(){}};
vm.createContext(context);vm.runInContext(fs.readFileSync(root+'dashboard-options.js','utf8'),context);
vm.runInContext(fs.readFileSync(root+'finance/dashboard.js','utf8').split('loadData().then')[0],context);
const original=decode('data.packed.txt');
const mdPanel=original.records.filter(r=>r.s==='Maryland' && r.a==='NCAA');
assert.equal(mdPanel.length,21);
for(const r of mdPanel) for(const key of ['fbcoaches','fbtickets','fbdonors','tickets','donors','fees','support','media','aid','coaches']) assert(Number.isFinite(r[key]));
assert.equal(mdPanel.find(r=>r.y===2025).fbcoaches,12576623);
const packs=['eada','ncaa','secondary'].map(x=>decode('sport-detail-'+x+'.packed.txt'));
context.packs=packs;context.original=original;
vm.runInContext(`DATA=original.records;spendingIndex=original.spendingIndex;for(const {catalogs,records} of packs){Object.assign(sportCatalogs,catalogs);DATA.push(...records);for(const [source,catalog] of Object.entries(catalogs)){METRICS[source]=Object.entries(catalog).map(([key,item])=>[key,item.label]);pivotKeys[source]={};for(const [key,item] of Object.entries(catalog))(pivotKeys[source][item.group] ||= []).push(key)}}`,context);
const run=code=>vm.runInContext(code,context);
els.source.value='EADA';els.metric.value='fbrev';els.year.value='2024';els.window.value='1';els.dollars.value='nominal';els.school.value='Maryland';run('view="trend";render()');assert(els['trend-headline'].innerHTML.includes('FY2024'));
els.source.value='EADA · Men’s basketball';els.metric.value='participants';els.year.value='2025';els.dollars.value='real';run('view="compare";render()');assert(els.bars.innerHTML.match(/data-school="Maryland">Maryland<\/button>[\s\S]*?<b>15<\/b>/));assert.equal(run('metricValue(DATA.find(x=>x.a===$("source").value&&x.s==="Maryland"&&x.y===2025),"participants","athletics")'),15);
assert(els['comparison-period'].textContent.includes('Count'));
els.metric.value='game_expense';els.dollars.value='nominal';run('render()');assert(els.bars.innerHTML.includes('2,794,615'));
els.source.value='NCAA filing · Men’s basketball';els.metric.value='n27';run('render()');assert(els.bars.innerHTML.includes('Tennessee'));assert(els.bars.innerHTML.match(/data-school="Maryland">Maryland<\/button>[\s\S]*?<b>\$452,374<\/b>/));
const md = (scope,year) => packs[1].records.find(r=>r.s==='Maryland' && r.a==='NCAA filing · '+scope && r.y===year);
for(let year=2004;year<=2025;year++) {
  const programs=['Football','Men’s basketball','Women’s basketball','Other sports (combined)','Non-program specific (Maryland only)'];
  for (const key of ['nTOTAL_EXPENSE','nTOTAL_REVENUE']) {
    const sum=programs.reduce((v,scope)=>v+md(scope,year)[key],0);
    assert(Math.abs(sum-md('Department total (Maryland only)',year)[key])<0.005);
  }
}
assert.equal(md('Men’s basketball',2025).n42A,131316);
assert.equal(md('Women’s golf',2025).n42A,1059);
assert.equal(md('Men’s wrestling',2021).nTOTAL_REVENUE,undefined);
assert.equal(md('Football',2004).n22,3011143);
assert.equal(md('Men’s baseball',2025).nTOTAL_EXPENSE,2521679);
els.source.value='NCAA secondary (provisional) · Men’s basketball';run('render()');assert(els.bars.innerHTML.includes('452,374'));assert(els['sport-source-note'].textContent.includes('Provisional'));assert.equal(run('METRICS[$("source").value].some(([k])=>k==="nTOTAL_REVENUE")'),false);
els.source.value='EADA · Men’s basketball';els.metric.value='revenue';els.window.value='3';els.school.value='Maryland';run('view="trend";render()');assert(els['trend-headline'].innerHTML.includes('FY2023–FY2025'));
for(const pack of packs){const keys=new Set();for(const row of pack.records){const key=[row.a,row.s,row.y].join('|');assert(!keys.has(key),key);keys.add(key);for(const k of Object.keys(pack.catalogs[row.a]))if(row[k]!=null)assert(Number.isFinite(row[k]));}}
console.log('Passed legacy source, sport-specific values, count formatting, multi-year trends, Maryland NCAA totals and missing fields, provisional source separation, and all record keys.');

assert.equal(md('Men’s baseball',2004).n28,116305);
assert.equal(md('Women’s lacrosse',2006).n22,196348.10);
assert.equal(md('Men’s track and field, x-country',2008).nTOTAL_REVENUE,1000);
assert.equal(md('Men’s tennis',2008).nTOTAL_REVENUE,undefined);
assert.equal(md('Men’s soccer',2011).n21,1000);
assert.equal(md('Men’s baseball',2014).n40,-9752);
