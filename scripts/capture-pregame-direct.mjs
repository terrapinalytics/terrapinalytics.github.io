/** Private draft: point-in-time archive independent of the live browser-facing Worker.
 * Reuses the deployed seasonRates calculation and ESPN's existing public source.
 */
import {appendFile, readFile, mkdir, writeFile} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
import {seasonRates} from '../assets/basketball-live/benchmarks.mjs';
export const origin = 'https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball';
const windowMs = 12 * 3600 * 1000;
const maryland = '120';
const time = e => Date.parse(e.date);
const state = e => e?.competitions?.[0]?.status?.type?.state;
export const eligible = (event, now) => state(event)==='pre' && now < time(event) && time(event)<=now+windowMs;
export const makeGet = (get = fetch) => {
  const cache = new Map();
  let requests = 0;
  return async (path, {fresh = false} = {}) => {
    if (!fresh && cache.has(path)) return cache.get(path);
    if (++requests > 90) throw Error('Bounded capture request limit exceeded');
    const promise = (async()=> {
      const res = await get(origin + path, {signal: AbortSignal.timeout(15000)});
      if (!res.ok) throw Error('ESPN '+path.split('?')[0]+' responded '+res.status);
      return res.json();
    })();
    cache.set(path,promise);
    try {return await promise;} catch(err) {cache.delete(path);throw err;}
  };
};
export async function schedule(get, team=maryland, season='') {
  const data=await get('/teams/'+team+'/schedule'+(season?'?season='+season:''));
  if(!Array.isArray(data.events)||!data.season?.year) throw Error('Invalid schedule');
  return data;
}
const validSummary=(v,gid,tip,now)=>{
  const h=v?.header;
  if(String(h?.id)!==gid||state(h)!=='pre') return false;
  const liveTip=time(h.competitions[0]);
  return Number.isFinite(liveTip)&&now<Math.min(tip,liveTip)&&Math.max(tip,liveTip)<=now+windowMs;
};
export async function capture(event,profiles,calendar,get,now=Date.now,compute=seasonRates) {
  const t=time(event),gid=String(event.id);
  if(!eligible(event,now()))return null;
  const ids=event.competitions[0].competitors.map(x=>String(x.team.id));
  if(!/^\d+$/.test(gid)||ids.length!==2||new Set(ids).size!==2||!ids.includes(maryland)||!ids.every(i=>/^\d+$/.test(i)))throw Error('Unexpected schedule');
  // Preflight summary is intentionally fetched from ESPN, not the Worker route which
  // explicitly refuses future summaries. No request if the scheduled window has passed.
  const query='/summary?event='+gid;
  if(!validSummary(await get(query,{fresh:true}),gid,t,now()))return null;
  const samples={};
  for(const id of ids){
    const teamCal=id===maryland?calendar:await schedule(get,id,String(calendar.season.year));
    // Reuse the same benchmark code as Basketball Live, not an alternate calculation.
    const sample=await compute(id,event,teamCal,async prior=>{
      const s=await get('/summary?event='+prior);
      if(String(s?.header?.id)!==String(prior)||s?.header?.competitions?.[0]?.status?.type?.completed!==true)
        throw Error('Not a validated completed prior game');
      return s;
    });
    if(!sample.players||typeof sample.players!=='object'||!Number.isFinite(sample.count)||!Number.isFinite(sample.total)||sample.count>sample.total||sample.count<1)
      throw Error('No valid benchmarks for '+id);
    samples[id]=sample;
  }
  const summary=await get(query,{fresh:true});
  if(!validSummary(summary,gid,t,now()))return null;
  const captured=new Date(now()).toISOString();
  if(Date.parse(captured)>=Math.min(t,time(summary.header.competitions[0])))return null;
  return {captured,event,profiles,benchmarks:samples,
    officials:summary.officials||summary.gameInfo?.officials||null,
    rosters:summary.rosters||summary.boxscore?.players||null,
    provenance:{schedule:'ESPN public schedule',summary:'ESPN public summary',benchmarks:'Terrapinalytics seasonRates on completed ESPN summaries',
      profilesThrough:profiles.through??null, benchmarkCoverage:Object.fromEntries(ids.map(id=>[id,{count:samples[id].count,total:samples[id].total,partial:samples[id].count!==samples[id].total}])), pregameRostersReported:!!(summary.rosters?.length||summary.boxscore?.players?.length)}};
}
async function main(){
  const get=makeGet(),calendar=await schedule(get),
        games=calendar.events.filter(e=>eligible(e,Date.now()));
  if(process.argv.includes('--check')){
    if(games.length&&process.env.GITHUB_ENV)await appendFile(process.env.GITHUB_ENV,'GAME_DAY=yes\n');
    console.log('Eligible games:',games.map(e=>e.id).join(',')||'none');return;
  }
  if(!games.length)throw Error('No pre-tip eligible game after profile refresh');
  const profiles=JSON.parse(await readFile('assets/basketball-live/profiles.json','utf8'));
  if(!profiles.teams||!profiles.through)throw Error('Missing profile data or through date');
  await mkdir('pregame',{recursive:true});
  for(const event of games){
    const data=await capture(event,profiles,calendar,get);
    if(!data)throw Error('Game no longer pre-tip; no artifact written');
    await writeFile('pregame/'+String(event.id)+'.json',JSON.stringify(data));
    console.log('Captured',event.id,'at',data.captured);
  }
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href)main().catch(e=>{console.error(e.message);process.exitCode=1;});
