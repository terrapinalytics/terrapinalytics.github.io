import assert from 'node:assert/strict';
import {test} from 'node:test';
import {capture,eligible,makeGet} from './capture-pregame-direct.mjs';
const tip='2026-12-29T23:30:00Z',now=Date.parse('2026-12-29T18:17Z');
const game={id:'401916302',date:tip,competitions:[{date:tip,status:{type:{state:'pre'}},competitors:[{team:{id:'120'}},{team:{id:'2515'}}]}]};
const calendar={season:{year:2027},events:[game]};
const summary=status=>({header:{id:game.id,competitions:[{date:tip,status:{type:{state:status}}}]},gameInfo:{}});
const complete={count:2,total:2,players:{}};
test('window includes Radford only prior to tip',()=>{
 assert(eligible(game,now));assert(!eligible(game,Date.parse(tip)));assert(!eligible(game,now-86400000));
});
test('capture uses two benchmarks and rechecks live summary; missing availability stays null',async()=>{
 let reads=0;
 const get=async p=>p.startsWith('/teams/')?calendar:(reads++,summary('pre'));
 const r=await capture(game,{through:'2026-12-28'},calendar,get,()=>now,async()=>complete);
 assert.equal(reads,2);assert.deepEqual(Object.keys(r.benchmarks).sort(),['120','2515']);
 assert.equal(r.officials,null);assert.equal(r.rosters,null);assert.equal(r.captured,new Date(now).toISOString());
});
test('live transition midcapture cannot produce a pregame artifact',async()=>{
 let reads=0;
 const r=await capture(game,{},calendar,async p=>p.startsWith('/teams/')?calendar:summary(++reads===1?'pre':'in'),()=>now,async()=>complete);
 assert.equal(r,null);
});
test('wrong summary game and entirely missing benchmark fail closed',async()=>{
 assert.equal(await capture(game,{},calendar,async()=>({header:{...summary('pre').header,id:'123'}}),()=>now,async()=>complete),null);
 await assert.rejects(capture(game,{},calendar,async p=>p.startsWith('/teams/')?calendar:summary('pre'),()=>now,async()=>({...complete,count:0})),/No valid/);
});
test('partial historical benchmark is labeled, not silently discarded',async()=>{
 const r=await capture(game,{},calendar,async p=>p.startsWith('/teams/')?calendar:summary('pre'),()=>now,async()=>({...complete,count:1}));
 assert.deepEqual(r.provenance.benchmarkCoverage['120'],{count:1,total:2,partial:true});
});
test('request cache and fresh flag',async()=>{
 let calls=0;const get=makeGet(async()=>({ok:true,json:async()=>({n:++calls})}));
 assert.equal((await get('/summary?event=1')).n,1);assert.equal((await get('/summary?event=1')).n,1);
 assert.equal((await get('/summary?event=1',{fresh:true})).n,2);
});
