const assert = require('node:assert/strict');
const {test} = require('node:test');

const sides = [
  {homeAway:'home',team:{id:1}},
  {homeAway:'away',team:{id:2}}
];

async function scoringRuns(events, spacing = 15) {
  const {scoreTrend} = await import('../assets/basketball-live/score-trend.mjs');
  let homeScore = 0, awayScore = 0;
  const plays = events.map(([home,away,clock],i) => {
    const seconds = clock ?? 1199-i*spacing;
    return {
      period:{number:1},
      clock:{displayValue:Math.floor(seconds/60)+':'+String(seconds%60).padStart(2,'0')},
      homeScore:homeScore+=home,
      awayScore:awayScore+=away
    };
  });
  return scoreTrend(plays,sides,{period:1}).runs.map(({team,points,allowed,killshots}) =>
    [team,points,allowed,killshots]);
}

test('shows the larger winning span around a killshot and keeps the shorter run on a tie', async () => {
  const streak = [[3,0],[3,0],[3,0],[2,0],[2,0]];
  assert.deepEqual(await scoringRuns([...streak,[0,2],[3,0],[2,0]]),[[0,18,2,[13]]]);
  assert.deepEqual(await scoringRuns([[2,0],[3,0],[0,2],...streak]),[[0,18,2,[13]]]);
  assert.deepEqual(await scoringRuns([...streak,[0,2],[2,0]]),[[0,13,0,[13]]]);
});

test('includes third and fourth killshots and excludes runs without ten unanswered points', async () => {
  const home = [[3,0],[3,0],[2,0],[2,0]];
  const away = home.map(([points]) => [0,points]);
  const events = [...home,...away,...home,...away,[3,0],[3,0],[3,0]];
  assert.deepEqual(await scoringRuns(events),[[0,10,0,[10]],[1,10,0,[10]],[0,10,0,[10]],[1,10,0,[10]]]);
});

test('keeps a long pure killshot and groups killshots sharing the same larger run', async () => {
  const streak = [[3,0],[3,0],[2,0],[2,0]];
  assert.deepEqual(await scoringRuns([...streak,[0,2],[3,0]],90),[[0,10,0,[10]]]);
  assert.deepEqual(await scoringRuns([...streak,[0,2],...streak]),[[0,20,2,[10,10]]]);
});

test('combines nearby same-team runs without double-counting and keeps separated runs distinct', async () => {
  const streak = tip=>[3,3,2,2].map((points,i)=>[points,0,tip-i*90]);
  const separate = [[0,10,0,[10]],[0,10,0,[10]]];
  assert.deepEqual(await scoringRuns([...streak(1190),[0,2,890],...streak(860)]),[[0,20,2,[10,10]]]);
  assert.deepEqual(await scoringRuns([...streak(1190),[0,3,900],[0,2,880],...streak(860)]),separate);
  assert.deepEqual(await scoringRuns([...streak(1190),[0,2,890],...streak(800)]),separate);
});

test('replays the Morgan State scoring span, including an out-of-order and-one', async () => {
  const scores = [
    [1019,40,36],[989,43,36],[962,45,36],[940,48,36],[869,49,36],[869,50,36],
    [842,52,36],[816,55,36],[792,58,36],[770,58,38],[758,60,38],[754,61,38],
    [735,61,40],[712,64,40],[680,65,40],[680,66,40],[669,68,40],[645,71,40],
    [645,70,40],[634,71,40],[601,73,40],[601,74,40],[573,75,40],[548,75,42]
  ];
  const events = scores.map(([clock,home,away],i)=>[
    home-(scores[i-1]?.[1] ?? 0),away-(scores[i-1]?.[2] ?? 0),clock
  ]);
  assert.deepEqual(await scoringRuns(events),[[0,35,4,[18,14]]]);
});
