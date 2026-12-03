const assert = require('node:assert/strict');
const {test} = require('node:test');

const colors = import('../assets/basketball-live/benchmark-colors.mjs');

test('keeps the center of both palettes muted', async () => {
  const {scaleColor} = await colors;
  assert.match(scaleColor(0), /green\) 0%/);
  assert.match(scaleColor(.5), /green\) 35%/);
  assert.match(scaleColor(-.5,true), /blue\) 35%/);
  assert.match(scaleColor(1,true), /orange\) 100%/);
});

test('fades small game and season samples, including rare events', async () => {
  const {rateColorSignal,scaleColor} = await colors;
  const tint = (game, season) => {
    const {difference,confidence} = rateColorSignal(game,season);
    return Number(scaleColor(difference,false,confidence).match(/ (\d+)%/)[1]);
  };
  assert.ok(tint([1,1],[100,200]) < tint([10,10],[100,200]));
  assert.ok(tint([10,10],[1,2]) < tint([10,10],[100,200]));
  assert.ok(tint([1,20],[0,200]) < 10);
  assert.ok(tint([0,40],[100,200]) > 70);
});
