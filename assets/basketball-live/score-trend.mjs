const HALF = 20 * 60;
const OVERTIME = 5 * 60;
const KILLSHOT_POINTS = 10;
const RUN_WINDOW = 4 * 60;
const RUN_GAP_SECONDS = 90;
const RUN_GAP_POINTS = 4;
const periodLength = period => period <= 2 ? HALF : OVERTIME;
const periodStart = period => period <= 2 ? (period-1)*HALF : 2*HALF+(period-3)*OVERTIME;
export const periodLabel = period => period <= 2 ? period+'H' : period === 3 ? 'OT' : (period-2)+'OT';

export function clockSeconds(clock) {
  const [minute,second] = String(clock ?? '').split(':');
  if (second !== undefined && /^\d+$/.test(minute) && /^\d+(\.\d+)?$/.test(second)) {
    return Number(minute)*60+Number(second);
  }
  return /^\d+(\.\d+)?$/.test(minute) ? Number(minute) : null;
}

function gameTime(period,remaining) {
  return periodStart(period)+Math.max(0,periodLength(period)-remaining);
}

export function gameElapsed(competition, plays=[]) {
  const {status = {}, competitors = []} = competition;
  const last = plays.at(-1);
  const period = Number(status.period) || Number(last?.period?.number) || 1;
  if (status.type?.completed) {
    const finalPeriod = Math.max(2,period,...competitors.map(side=>side.linescores?.length ?? 0));
    return periodStart(finalPeriod)+periodLength(finalPeriod);
  }
  if (status.type?.name === 'STATUS_HALFTIME') return HALF;
  const remaining = clockSeconds(status.displayClock);
  const recorded = clockSeconds(last?.clock?.displayValue);
  return Math.max(
    remaining == null ? 0 : gameTime(period,remaining),
    recorded == null ? 0 : gameTime(Number(last.period?.number) || period,recorded)
  );
}

const playScore = (play,side) => {
  const score = play[side.homeAway+'Score'];
  return score != null && /^\d+$/.test(String(score)) ? Number(score) : null;
};

function runAt(points,team,start,end) {
  return {
    start,end,team,
    points:points[end].scores[team]-points[start-1].scores[team],
    allowed:points[end].scores[1-team]-points[start-1].scores[1-team]
  };
}

function orderSimultaneousScores(points) {
  const follows = (a,b) => b.scores.every((score,i)=>score>=a.scores[i]);
  for (let first=1; first<points.length;) {
    let end = first+1;
    while (points[end]?.time===points[first].time && points[end].period===points[first].period) end++;
    if (end-first>1) {
      // ESPN can deliver an and-one free throw before its basket at the same clock reading.
      const ordered = points.slice(first,end).sort((a,b)=>(a.scores[0]+a.scores[1])-(b.scores[0]+b.scores[1]));
      if (points[end] && follows(points[first-1],ordered[0]) && follows(ordered.at(-1),points[end]) &&
          ordered.every((point,i)=>!i || follows(ordered[i-1],point))) {
        points.splice(first,ordered.length,...ordered);
      }
    }
    first = end;
  }
  return points.filter((point,i)=>!i || point.scores.some((score,side)=>score!==points[i-1].scores[side]));
}

function extendRun(points,scoringTeams,team,first,last) {
  const period = points[first].period;
  const duration = (start,end) => points[end].time-points[start].time;
  let best = runAt(points,team,first,last);
  const swing = run => run.points-run.allowed;
  const inPeriod = i => points[i]?.period === period && scoringTeams[i] >= 0;
  if (points[last].period !== period || duration(first,last) > RUN_WINDOW) return best;

  for (let start = first; inPeriod(start) && duration(start,last) <= RUN_WINDOW; start--) {
    if (scoringTeams[start] !== team) continue;
    for (let end = last; inPeriod(end) && duration(start,end) <= RUN_WINDOW; end++) {
      if (scoringTeams[end] !== team) continue;
      const candidate = runAt(points,team,start,end);
      if (swing(candidate) > swing(best) || (swing(candidate) === swing(best) &&
          duration(start,end) < duration(best.start,best.end))) best = candidate;
    }
  }
  return best;
}

function scoringRuns(points) {
  const scoringTeams = points.map(({scores},i) => {
    if (i === 0) return -1;
    const [a,b] = scores.map((score,k)=>score-points[i-1].scores[k]);
    return a > 0 && b === 0 ? 0 : b > 0 && a === 0 ? 1 : -1;
  });
  const runs = [];
  let first = 1;
  for (let last = 1; last < points.length; last++) {
    const team = scoringTeams[last];
    if (team === scoringTeams[last+1]) continue;
    if (team >= 0) {
      const unanswered = points[last].scores[team]-points[first-1].scores[team];
      if (unanswered >= KILLSHOT_POINTS) {
        const run = extendRun(points,scoringTeams,team,first,last);
        const previous = runs.at(-1);
        // Keep the individual killshots, but count every point in the combined span only once.
        if (previous?.team===team && points[previous.end].period===points[run.start].period &&
            points[run.start].time-points[previous.end].time<=RUN_GAP_SECONDS &&
            points[run.start-1].scores[1-team]-points[previous.end].scores[1-team]<=RUN_GAP_POINTS) {
          runs[runs.length-1] = {
            ...runAt(points,team,Math.min(previous.start,run.start),Math.max(previous.end,run.end)),
            killshots:[...previous.killshots,unanswered]
          };
        } else {
          runs.push({...run,killshots:[unanswered]});
        }
      }
    }
    first = last+1;
  }
  return runs.sort((a,b)=>a.end-b.end).map(({end,...run}) => {
    const {time,scores,period,clock} = points[end];
    return {...run,end:time,scores,period,clock};
  });
}

export function scoreTrend(plays,sides,status) {
  const recent = plays.at(-1);
  const period = Number(status.period) || Number(recent?.period?.number) || 1;
  const timeLeft = clockSeconds(status.displayClock);
  const counters = sides.map(()=>({fouls:0,timeoutsRemaining:4}));
  const timeouts = sides.map(()=>[]);
  const byTeam = new Map(sides.map(({team},i)=>[String(team.id),i]));
  let points = [{time:0,scores:[0,0]}];
  let latest = 0;

  for (const play of plays) {
    const playPeriod = Number(play.period?.number);
    const team = byTeam.get(String(play.team?.id));
    const type = String(play.type?.text ?? '').toLowerCase().replace(/[^a-z]/g,'');
    if (team !== undefined) {
      if (playPeriod === period && type.includes('foul') && !type.includes('drawn')) counters[team].fouls++;
      if (playPeriod > 0 && playPeriod <= period && type.includes('timeout') && !/official|media|tv/.test(type)) {
        const full = type === 'regulartimeout' || type === 'fulltimeout' || /60.second|full timeout/i.test(play.text ?? '');
        timeouts[team].push({period:playPeriod,full});
      }
    }

    const remaining = clockSeconds(play.clock?.displayValue);
    if (!playPeriod || remaining == null) continue;
    latest = Math.max(latest,gameTime(playPeriod,remaining));
    const scores = sides.map(side=>playScore(play,side));
    if (scores.some(score=>score===null)) continue;
    const previous = points.at(-1).scores;
    if (scores.every((score,i)=>score===previous[i])) continue;
    points.push({time:latest,scores,period:playPeriod,clock:play.clock.displayValue});
  }
  points = orderSimultaneousScores(points);
  const runs = scoringRuns(points);

  // Three 30s and one 60s. At most two 30s survive halftime; each OT adds one timeout.
  timeouts.forEach((used,i) => {
    const firstHalfShort = used.filter(t=>t.period===1 && !t.full).length;
    const expired = Number(period>1 && firstHalfShort===0);
    const extra = Math.max(0,period-2-Number(period>2 && (timeLeft===OVERTIME ||
      (timeLeft==null && Number(recent?.period?.number)<period))));
    counters[i].timeoutsRemaining = Math.max(0,4-expired+extra-used.length);
  });

  const end = periodStart(Math.max(2,period))+periodLength(Math.max(2,period));
  const elapsed = Math.min(end,Math.max(latest,timeLeft == null ? 0 : gameTime(period,timeLeft),
    status.type?.completed ? end : 0));
  if (elapsed > points.at(-1).time) points.push({time:elapsed,scores:points.at(-1).scores});
  return {points,runs,end,period,counters};
}

export function trendSnapshot(points,time) {
  const latest = points.at(-1).time;
  const elapsed = Math.max(0,Math.min(latest,time));
  const period = elapsed <= 2*HALF ? Math.max(1,Math.ceil(elapsed/HALF))
    : 2+Math.ceil((elapsed-2*HALF)/OVERTIME);
  const remaining = Math.max(0,Math.ceil(periodLength(period)-(elapsed-periodStart(period))));
  const clock = Math.floor(remaining/60)+':'+String(remaining%60).padStart(2,'0');
  const scores = points.findLast(point=>point.time<=elapsed).scores;
  return {elapsed,remaining,clock,period,scores};
}
