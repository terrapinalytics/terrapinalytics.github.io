const {test}=require('node:test');
const assert=require('node:assert/strict');
test('research API bounded routes, cache, HEAD, error handling',async()=>{
  const {serve}=await import('../services/research-api/worker.mjs');
  let calls=0;const data=new Map(), pending=[];
  const cache={match:async r=>data.get(r.url)?.clone(),put:async(r,v)=>data.set(r.url,v)};
  const upstream=async (u,opts)=>{calls++;assert.equal(opts.redirect,'follow');assert.equal(u,'https://terrapinalytics.github.io/assets/research/catalog.json');return Response.json({ok:true});};
  const req=(path,method='GET')=>serve(new Request('https://api.example'+path,{method}),cache,upstream,p=>pending.push(p));
  assert.equal((await req('/v1/catalog?x=1')).status,404);
  assert.equal((await req('/v1/private')).status,404);
  assert.equal((await req('/v1/catalog','POST')).status,405);
  assert.deepEqual(await (await req('/v1/catalog')).json(),{ok:true});
  await Promise.all(pending);
  assert.equal((await req('/v1/catalog','HEAD')).status,200);
  assert.equal(calls,1);
  const fail=await serve(new Request('https://api.example/v1/quality'),cache,async()=>new Response('bad',{status:404}),()=>{});
  assert.equal(fail.status,503);
});
