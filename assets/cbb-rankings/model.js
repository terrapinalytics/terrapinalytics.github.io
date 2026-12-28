/* Common denominators for all schools. Unknown salary is never ranked as zero. */
(function(root){
'use strict';
const groups={performance:['kenpom_25yr','kenpom_10yr','deep_tournament_success','tournament_bid_rate'],resources:['revenue','roster_budget','salary'],fans:['historical_attendance','arena_utilization'],talent:['top100_recruiting','top50_premium','geographic_market','portal']};
// Match the first six FBS job-tier rank boundaries; the 79-school cohort ends in Tier 7.
const tierEnds=Object.freeze([11,19,29,44,58,68,79]);
function jobTier(rank){
 if(!Number.isInteger(rank)||rank<1||rank>tierEnds[tierEnds.length-1])return null;
 return tierEnds.findIndex(end=>rank<=end)+1;
}
function tierLabel(t){return 'Tier '+t+' ('+(t===1?1:tierEnds[t-2]+1)+'–'+tierEnds[t-1]+')'}
function score(s,weights,salaryOn=false,arenaBounds=false,n=79){
 const w={...weights,salary:salaryOn?(weights.salary??0):0}; const total=Object.values(w).reduce((a,b)=>a+b,0);
 if(!(total>0))return {point:null,low:null,high:null};
 let low=0,high=0,point=0,unknown=false;
 for(const [key,weight] of Object.entries(w)){
  if(!weight)continue;
  const v=s.metrics[key];
  if(v==null){unknown=true;high+=weight*100;continue;}
  point+=v*weight;
  if(key==='arena_utilization'&&arenaBounds){
   low+=weight*100*(n-s.arenaRankHigh)/(n-1);
   high+=weight*100*(n-s.arenaRankLow)/(n-1);
  }else{low+=v*weight;high+=v*weight;}
 }
 return {point:unknown?null:point/total,low:low/total,high:high/total};
}
function rankAll(schools,weights,salaryOn=false){
 const eps=1e-7;
 let rows=schools.map(s=>({...s,...score(s,weights,salaryOn,true,schools.length)}));
 for(const a of rows){
  a.best=1+rows.filter(b=>b.school!==a.school&&b.low>a.high+eps).length;
  a.worst=1+rows.filter(b=>b.school!==a.school&&b.high>a.low+eps).length;
  a.rank=salaryOn?null:1+rows.filter(b=>b.point>a.point+eps).length;
  a.tier=jobTier(a.rank);
  a.tierBest=salaryOn?jobTier(a.best):a.tier;
  a.tierWorst=salaryOn?jobTier(a.worst):a.tier;
  a.groups={};
  for(const [k,keys] of Object.entries(groups)){
   const ww=Object.fromEntries(keys.map(key=>[key,weights[key]]));
   a.groups[k]=score(a,ww,salaryOn,false,schools.length);
  }
 }
 return rows;
}
const api={groups,score,rankAll,jobTier,tierEnds,tierLabel};
if(typeof module!=='undefined')module.exports=api;else root.CBBModel=api;
})(typeof window!=='undefined'?window:globalThis);
