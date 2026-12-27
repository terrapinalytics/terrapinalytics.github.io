const origin='https://terrapinalytics.github.io';
export default {async fetch(request,env){
  const url=new URL(request.url);
  if(request.method!=='GET'||url.pathname!=='/local'||request.headers.get('origin')!==origin)return new Response(null,{status:403});
  const headers={'Access-Control-Allow-Origin':origin,'X-Robots-Tag':'noindex','Cache-Control':'private, max-age=3600'};
  const {success}=await env.LOCAL_LIMIT.limit({key:request.headers.get('cf-connecting-ip')||'guest'});
  if(!success)return new Response(null,{status:429,headers});
  const rows=localPlayers(Object.fromEntries(url.searchParams));
  return Response.json(rows,{status:rows?200:400,headers});
}};
