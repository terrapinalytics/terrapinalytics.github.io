const number = v => v == null || !/^\d+$/.test(String(v)) ? null : Number(v);
const pair = v => /^\d+-\d+$/.test(v ?? '') ? v.split('-').map(Number) : [null, null];
const sum = (...values) => values.includes(null) ? null : values.reduce((a,b) => a+b,0);
const scale = (value, weight) => value === null || weight === null ? null : value * weight;
const minus = (a,b) => sum(a,scale(b,-1));
export const rate = ([n,d]) => n != null && d > 0 ? 100*n/d : null;
export const fmt = (n, digits=1) => n == null ? '—' : n.toFixed(digits);
export const line = (m,a) => m == null || a == null ? '—' : m+'–'+a;
export function parse(get) {
  const [fgm,fga] = pair(get('fieldGoalsMade-fieldGoalsAttempted'));
  const [threeM,threeA] = pair(get('threePointFieldGoalsMade-threePointFieldGoalsAttempted'));
  const [ftm,fta] = pair(get('freeThrowsMade-freeThrowsAttempted'));
  return {fgm,fga,threeM,threeA,ftm,fta,twoM:minus(fgm,threeM),twoA:minus(fga,threeA),
    orb:number(get('offensiveRebounds')),drb:number(get('defensiveRebounds')),
    to:number(get('totalTurnovers') ?? get('turnovers')),pts:number(get('points')),
    min:get('minutes'),ast:number(get('assists')),stl:number(get('steals')),
    blk:number(get('blocks')),pf:number(get('fouls'))};
}

const effectiveMakes = s => sum(s.fgm,scale(s.threeM,.5));
const used = s => sum(s.fga,s.to,scale(s.fta,.475));
export function teamPairs(s, opponent) {
  return [[effectiveMakes(s),s.fga],[s.to,minus(used(s),s.orb)],
    [s.orb,sum(s.orb,opponent.drb)],[s.fta,s.fga]];
}
export function minutes(value) {
  if (/^\d+:\d{2}$/.test(value ?? '')) {
    const [m, seconds] = value.split(':').map(Number);
    return m + seconds / 60;
  }
  return /^\d+(\.\d+)?$/.test(value ?? '') ? Number(value) : null;
}

export function playerLines(game, teamId, includeRoster=false) {
  const groups = game.boxscore?.players?.find(t => String(t.team.id) === teamId)?.statistics ?? [];
  return groups.flatMap(g => g.athletes.filter(p => includeRoster || (!p.didNotPlay && p.stats?.length)).map(p => ({
    id:String(p.athlete.id),starter:p.starter,name:p.athlete.displayName,shortName:p.athlete.shortName,
    position:p.athlete.position?.abbreviation,
    stats:parse(key => p.stats?.[g.keys.indexOf(key)])
  })));
}

function reboundTotals(players) {
  if (!players.length) return {minutes:null,orb:null,drb:null};
  return {
    // Live box scores can contain a dash for a player who just entered.
    minutes:players.reduce((total,p) => total+(minutes(p.stats.min) ?? 0),0),
    orb:sum(...players.map(p => p.stats.orb)),
    drb:sum(...players.map(p => p.stats.drb))
  };
}

// Dean Oliver's individual points produced and possessions, using the CBB FT weight.
function production(p,t,opp,share) {
  const keys = ['fgm','fga','threeM','ftm','fta','to','ast','orb','pts'];
  if (!(share > 0) || opp.drb == null || keys.some(k=>p[k]==null || t[k]==null)) return [null,null];
  const div = (n,d) => d > 0 ? n/d : 0;
  const ftPoss = s => .475*s.fta*(1-(1-div(s.ftm,s.fta))**2);
  const scoring = t.fgm + ftPoss(t);
  const play = div(scoring,used(t));
  const reb = div(t.orb,t.orb+opp.drb);
  const weight = div((1-reb)*play,(1-reb)*play+reb*(1-play));
  const keep = 1-div(t.orb,scoring)*weight*play;
  const qAst = share*1.14*div(t.ast-p.ast,t.fgm) +
    (1-share)*div(t.ast*share-p.ast,t.fgm*share-p.fgm);
  // Sparse box scores can produce an impossible estimate of the assisted share.
  if (!(qAst >= 0 && qAst <= 1)) return [null,null];
  const fgCredit = 1-.5*div(p.pts-p.ftm,2*p.fga)*qAst;
  const astPart = .5*div(t.pts-t.ftm-p.pts+p.ftm,2*(t.fga-p.fga))*p.ast;
  const orbPart = p.orb*weight*play;
  const scoringPoss = (p.fgm*fgCredit+astPart+ftPoss(p))*keep+orbPart;
  const possessions = scoringPoss+(p.fga-p.fgm)*(1-1.07*reb)+
    .475*p.fta*(1-div(p.ftm,p.fta))**2+p.to;
  const astPoints = 2*div(t.fgm-p.fgm+.5*(t.threeM-p.threeM),t.fgm-p.fgm)*astPart;
  const produced = ((2*p.fgm+p.threeM)*fgCredit+astPoints+p.ftm)*keep+orbPart*div(t.pts,scoring);
  const efficiency = produced / possessions;
  if (possessions < 2 || !(efficiency >= 0 && efficiency <= 4)) return [null,null];
  return [produced,possessions];
}

function playerPairs(s, own, other, team, opponent) {
  const played = minutes(s.min);
  const share = own.minutes > 0 && played != null ? played * 5 / own.minutes : null;
  return [[effectiveMakes(s),s.fga],[s.to,used(s)],
    [s.orb,scale(sum(own.orb,other.drb),share)],
    [s.drb,scale(sum(own.drb,other.orb),share)],
    [s.fta,s.fga],[used(s),scale(used(team),share)],production(s,team,opponent,share)];
}
export const clockLabel = seconds => Math.floor(seconds/60)+':'+String(Math.floor(seconds%60)).padStart(2,'0');

export function assembleBox(s,opponent,players,opponentPlayers) {
  const ownRebounds = reboundTotals(players);
  const otherRebounds = reboundTotals(opponentPlayers);
  const totals = {
    ...s,
    pts:s.pts ?? sum(scale(s.fgm,2),s.threeM,s.ftm),
    min:s.min ?? (ownRebounds.minutes==null ? null : Math.round(ownRebounds.minutes))
  };
  const ranked = players.map(player=>({...player,pairs:playerPairs(player.stats,ownRebounds,otherRebounds,totals,opponent)}))
    .sort((a,b)=>(minutes(b.stats.min) ?? -1)-(minutes(a.stats.min) ?? -1));
  return {stats:totals,opponent,pairs:teamPairs(totals,opponent),players:ranked};
}

export function unpack(game, teamId) {
  const sides = game.boxscore?.teams ?? [];
  const own = sides.find(t => String(t.team.id) === teamId);
  const other = sides.find(t => String(t.team.id) !== teamId);
  if (!own || !other) return null;
  const totals = t => {
    const stats = new Map(t.statistics.map(s => [s.name,s.displayValue]));
    return parse(key => stats.get(key));
  };
  return assembleBox(totals(own),totals(other),playerLines(game,teamId),playerLines(game,String(other.team.id)));
}
