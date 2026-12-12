export const foulKinds = ['shooting','other_personal','offensive','looseball','flagrant','technical','unknown'];
export const foulNames = ['Shooting','Other non-shooting','Offensive','Loose-ball','Flagrant','Technical','Unresolved'];
export const sumCounts = counts => counts.reduce((total,count)=>total+count,0);

export function reconcileGameTypes(game) {
  if (!game.clean) return game;
  const technical = foulKinds.indexOf('technical');
  const home = sumCounts(game.ht);
  const away = sumCounts(game.at);
  if (home === game.hf && away === game.af) return game;

  // Some audited box scores exclude technical fouls.
  if (home - game.ht[technical] !== game.hf || away - game.at[technical] !== game.af) {
    return {...game,clean:false};
  }
  const withoutTechnicals = counts => counts.map((count,i)=>i===technical ? 0 : count);
  return {...game,ht:withoutTechnicals(game.ht),at:withoutTechnicals(game.at)};
}

export function playFoulType(play) {
  const type = String(play.type?.text ?? '').replace(/([a-z])([A-Z])/g,'$1 $2');
  const description = String(play.text ?? '');
  if (!/foul/i.test(type) || /drawn/i.test(type)) return -1;
  const detail = type+' '+description;
  if (/\bflagrant\b/i.test(detail)) return 4;
  if (/\btechnical\b/i.test(detail)) return 5;
  if (/\boffensive foul\b|\bcharging\b|\bplayer.control\b/i.test(detail)) return 2;
  if (/\bloose.ball\b/i.test(detail)) return 3;
  if (/\bnon.shooting\b|\baway.from.the.play\b|\bbonus foul\b|\bintentional foul\b/i.test(detail)) return 1;
  if (/\bshooting\b|\bshoots?\b/i.test(detail)) return 0;
  return 6;
}
