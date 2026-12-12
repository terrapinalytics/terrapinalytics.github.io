import {foulKinds,reconcileGameTypes} from '../fouls/foul-types.mjs';

// Each observation is a whole game worked by a crew. Whistles are unattributed.
const normalize = name => name.normalize('NFKD').replace(/\p{M}/gu,'')
  .toLowerCase().replace(/[^\p{L}]/gu,'');

function summarize(games) {
  const totals = {minutes:0, fouls:0, homeGames:0, homeMinutes:0, homeMargin:0};
  const counts = foulKinds.map(()=>0);
  let typeGames = 0, typeMinutes = 0;
  for (const game of games) {
    const minutes = game.minutes ?? 40;
    if (game.clean) {
      typeGames++;
      typeMinutes += minutes;
      counts.forEach((_,i)=>{counts[i] += game.ht[i]+game.at[i];});
    }
    totals.minutes += minutes;
    totals.fouls += game.hf + game.af;
    if (game.n) continue;
    totals.homeGames++;
    totals.homeMinutes += minutes;
    totals.homeMargin += game.af - game.hf;
  }
  return {
    games:games.length, homeGames:totals.homeGames, typeGames,
    typeRates:counts.map(count=>typeMinutes ? 40*count/typeMinutes : null),
    fouls:totals.minutes ? 40*totals.fouls/totals.minutes : null,
    homeMargin:totals.homeMinutes ? 40*totals.homeMargin/totals.homeMinutes : null
  };
}

export function crewTendencies(games,names,cutoff,eventId) {
  const eligible = [...new Map(games.filter(g=>g.date < cutoff && String(g.id)!==String(eventId) &&
    g.p>0 && Number.isFinite(g.hf) && Number.isFinite(g.af) && g.refs?.length===3)
    .map(g=>[String(g.id),reconcileGameTypes(g)])).values()];
  const assignments = new Map();
  const keys = names.map(normalize);
  const crewGames = [];
  for (const game of eligible) {
    const members = new Set(game.refs.map(normalize));
    for (const member of members) {
      if (!assignments.has(member)) assignments.set(member,[]);
      assignments.get(member).push(game);
    }
    if (keys.some(key=>members.has(key))) crewGames.push(game);
  }
  const rates = new Map([...assignments].map(([name,games])=>[name,summarize(games)]));
  const officials = names.map((name,i)=>{
    const worked = new Set(assignments.get(keys[i]) ?? []);
    return {name,...(rates.get(keys[i]) ?? summarize([])),
      benchmark:summarize(eligible.filter(game=>!worked.has(game)))};
  });
  const workedByCrew = new Set(crewGames);
  const distribution = (metric,count) => [...rates.values()].filter(r=>r[count]>=3).map(r=>r[metric]);
  return {
    officials,
    crew:names.length===3 && officials.every(ref=>ref.games) ? {...summarize(crewGames),benchmark:summarize(eligible.filter(game=>!workedByCrew.has(game)))} : null,
    average:summarize(eligible),
    peers:{fouls:distribution('fouls','games'),homeMargin:distribution('homeMargin','homeGames'),
      types:foulKinds.map((_,i)=>[...rates.values()].filter(r=>r.typeGames>=3).map(r=>r.typeRates[i]))}
  };
}

export function refPercentile(value,peers) {
  if (!Number.isFinite(value) || peers.length < 2) return null;
  const below = peers.filter(peer=>peer<value).length;
  const tied = peers.filter(peer=>peer===value).length;
  return (below+tied/2)/peers.length;
}
