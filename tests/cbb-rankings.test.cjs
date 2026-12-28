const assert=require('node:assert/strict'),fs=require('node:fs'),zlib=require('node:zlib'),path=require('node:path');
const dir=path.join(__dirname,'../assets/cbb-rankings'),M=require(path.join(dir,'model.js'));
const d=JSON.parse(zlib.gunzipSync(Buffer.from(fs.readFileSync(path.join(dir,'data.packed.txt'),'utf8'),'base64')));
const r=M.rankAll(d.schools,d.weights),f=M.rankAll(d.schools,d.weights,true);
assert.equal(r.length,79);assert.equal(new Set(r.map(s=>s.school)).size,79);
for(const a of r){assert.equal(a.rank,a.benchmark.rank,a.school);assert.ok(Math.abs(a.point-a.benchmark.score)<1e-6);assert.ok(a.best<=a.worst)}
assert.equal(r.find(x=>x.school==='Maryland').rank,24);
assert.deepEqual([f.find(x=>x.school==='Maryland').best,f.find(x=>x.school==='Maryland').worst],[22,22]);
assert.equal(f.filter(x=>x.metrics.salary==null).length,6);
for(const a of f){assert.ok(a.low<=a.high);assert.ok(a.best<=a.worst);assert.equal(a.rank,null);if(a.salaryYears<7)assert.equal(a.point,null)}
assert.equal(d.schools.reduce((n,s)=>n+s.salaryYears,0),693);
const only={...d.weights};Object.keys(only).forEach(k=>only[k]=0);only.revenue=100;const rr=M.rankAll(d.schools,only);assert.ok(rr.every(a=>Math.abs(a.point-a.metrics.revenue)<1e-7));assert.equal(rr.find(a=>a.school==='Maryland').groups.fans.point,null);
assert.ok(d.schools.every(s=>s.history.length===26&&s.recruiting.length===17));
for(const s of d.schools){const q=s.recruiting.filter(h=>h.year>=2012);for(const k of ['top100','top50','market100','market250'])assert.ok(Math.abs(q.reduce((n,h)=>n+h[k],0)/q.length-s.summary[k])<1e-6,s.school+' '+k);}
console.log('79 baseline ranks and scores match audit; salary intervals, missing salary, custom weights, historical coverage PASS');
assert.deepEqual(M.tierEnds,[11,19,29,44,58,68,79]);
assert.deepEqual(M.tierEnds.map((_,i)=>r.filter(a=>a.tier===i+1).length),[11,8,10,15,14,10,11]);
assert.equal(M.jobTier(0),null);assert.equal(M.jobTier(80),null);assert.equal(M.jobTier(null),null);
for(const a of r){assert.equal(a.tier,M.jobTier(a.rank));assert.equal(a.tierBest,a.tier);assert.equal(a.tierWorst,a.tier)}
for(const a of f){assert.equal(a.tier,null);assert.equal(a.tierBest,M.jobTier(a.best));assert.equal(a.tierWorst,M.jobTier(a.worst));assert.ok(a.tierBest<=a.tierWorst)}
assert.equal(r.find(a=>a.school==='Maryland').tier,3);
assert.ok(rr.every(a=>a.tier===M.jobTier(a.rank)));
const vm=require('node:vm');
const carousel=fs.readFileSync(path.join(dir,'../cbb-carousel/index.html'),'utf8');
const start=carousel.indexOf('const [data,reports]='),end=carousel.indexOf('\nconst $=',start);
const snapshot=vm.runInNewContext(carousel.slice(start,end)+'\ndata');
assert.equal(snapshot.length,r.length);
for(const a of snapshot){const rank=r.find(x=>x.school===a.school);assert.ok(rank,a.school);assert.equal(a.rank,rank.rank,a.school);assert.equal(M.jobTier(a.rank),rank.tier,a.school)}
new vm.Script(carousel.slice(carousel.indexOf('<script>')+8,carousel.indexOf('</script>',carousel.indexOf('<script>'))));
console.log('Tier boundaries, counts, optional salary intervals, custom weights and all 79 carousel ranks PASS');
