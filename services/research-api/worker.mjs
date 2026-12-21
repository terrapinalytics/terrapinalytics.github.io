// Fixed public snapshots only; no SQL, user URLs, secrets, or arbitrary upstream requests.
const base = 'https://terrapinalytics.github.io/assets/research/';
const routes = new Set(['catalog','quality','finance-coverage','contracts','backtest']);
export async function serve(request, cache, fetcher, defer) {
  const url = new URL(request.url);
  const headers = {'Access-Control-Allow-Origin':'*','Content-Type':'application/json','X-Content-Type-Options':'nosniff'};
  const reply = (body,status) => new Response(JSON.stringify(body),{status,headers:{...headers,'Cache-Control':'no-store'}});
  if (!['GET','HEAD'].includes(request.method)) return reply({error:'Method not allowed'},405);
  const route = /^\/v1\/([a-z-]+)$/.exec(url.pathname)?.[1];
  if (!routes.has(route) || url.search) return reply({error:'Unknown route'},404);
  const source = base+route+'.json';
  const key = new Request(source);
  let data = await cache.match(key);
  if (!data) {
    try {
      // Follow the fixed public Pages origin's normal redirects; avoid runtime-specific abort helpers.
      const res = await fetcher(source,{redirect:'follow'});
      if (!res.ok || !res.headers.get('content-type')?.includes('json')) return reply({error:'Snapshot unavailable'},503);
      data = new Response(res.body,{headers:{...headers,'Cache-Control':'public, max-age=300'}});
      defer(cache.put(key,data.clone()).catch(()=>{}));
    } catch {return reply({error:'Snapshot unavailable'},503);}
  }
  return request.method==='HEAD'?new Response(null,{status:data.status,headers:data.headers}):data;
}
export default {fetch(request,env,ctx){ return serve(request,caches.default,fetch,p=>ctx.waitUntil(p)); }};
