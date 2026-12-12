import {foulNames,reconcileGameTypes,sumCounts} from '../fouls/foul-types.mjs';

export function teamFoulBenchmarks(games,teams,cutoff,eventId) {
  const empty = () => ({minutes:0,games:0,committed:foulNames.map(()=>0),drawn:foulNames.map(()=>0)});
  const peer = empty();
  const records = new Map();
  const add = (sample,committed,drawn,minutes) => {
    sample.minutes += minutes;
    sample.games++;
    committed.forEach((count,i)=>{sample.committed[i] += count;sample.drawn[i] += drawn[i];});
  };
  for (const raw of games) {
    if (!raw.clean || raw.date>=cutoff || String(raw.id)===String(eventId)) continue;
    const game = reconcileGameTypes(raw);
    if (!game.clean || game.ht.at(-1) || game.at.at(-1)) continue;
    const minutes = game.minutes ?? 40;
    for (const [id,committed,drawn] of [[game.h,game.ht,game.at],[game.a,game.at,game.ht]]) {
      const key = String(id);
      if (!records.has(key)) records.set(key,empty());
      add(records.get(key),committed,drawn,minutes);
      if (!teams.includes(key)) add(peer,committed,drawn,minutes);
    }
  }
  const rates = sample => {
    const per40 = counts => [...counts.slice(0,-1),sumCounts(counts)].map(count=>sample.minutes ? 40*count/sample.minutes : null);
    return {games:sample.games,committed:per40(sample.committed),drawn:per40(sample.drawn)};
  };
  const peers = [...records].filter(([id,sample])=>!teams.includes(id) && sample.games>=3)
    .map(([,sample])=>rates(sample));
  return {teams:teams.map(id=>rates(records.get(id) ?? empty())),peer:rates(peer),peers};
}
