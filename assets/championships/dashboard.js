const $ = id => document.getElementById(id);
const titleFormat = new Intl.NumberFormat(undefined, {maximumFractionDigits: 1});
const fmt = number => titleFormat.format(number);
const esc = value => String(value).replace(/[&<>"']/g, char => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
})[char]);
const filters = {sport: 'p', tier: 'k', season: 'y', type: 't'};
const schoolColors = new Map([
  ['Illinois', '#E84A27'], ['Indiana', '#990000'], ['Iowa', '#FFCD00'],
  ['Johns Hopkins', '#68ACE5'], ['Maryland', '#E03A3E'], ['Michigan', '#00274C'],
  ['Michigan State', '#18453B'], ['Minnesota', '#7A0019'], ['Nebraska', '#E41C38'],
  ['Northwestern', '#4E2A84'], ['Notre Dame', '#0C2340'], ['Ohio State', '#BB0000'],
  ['Oregon', '#007030'], ['Penn State', '#041E42'], ['Purdue', '#CFB991'],
  ['Rutgers', '#CC0033'], ['UCLA', '#2774AE'], ['USC', '#990000'],
  ['Washington', '#4B2E83'], ['Wisconsin', '#C5050C'],
]);
let data = [], exportRows = [];
let seasons = [];

async function loadData() {
  const response = await fetch('data.packed.txt');
  if (!response.ok) throw new Error('Data request ' + response.status);
  const packed = await response.text();
  const bytes = Uint8Array.from(atob(packed.trim()), char => char.charCodeAt(0));
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
  return new Response(stream).json();
}

function addCoChampionCounts(records) {
  const titleKey = record => JSON.stringify([record.y, record.p, record.g, record.t]);
  const winners = new Map();

  for (const record of records) {
    const key = titleKey(record);
    if (!winners.has(key)) winners.set(key, new Set());
    winners.get(key).add(record.s);
  }

  return records.map(record => ({...record, champions: winners.get(titleKey(record)).size}));
}

function options(id, values, all) {
  $(id).innerHTML = '<option value="">' + all + '</option>' + values.map(value =>
    `<option value="${esc(value)}">${esc(value)}</option>`
  ).join('');
}

function plotBars(id, items, school) {
  const max = Math.max(1, ...items.map(([, value]) => value));
  $(id).innerHTML = items.length ? items.map(([name, value]) => {
    const label = id === 'bars'
      ? `<button class="title-drill-button" type="button" data-title-school="${esc(name)}">${TeamLogos.label(name)}</button>`
      : `<button class="title-drill-button" type="button" data-title-sport="${esc(name)}">${esc(name)}</button>`;
    const color = schoolColors.get(school ?? name);
    const fillColor = color ? `;background-color:${color}` : '';
    return `<div class="barrow"><span class="name" title="${esc(name)}">${label}</span><div class="track"><div class="fill" style="width:${Math.max(0, value / max * 100)}%${fillColor}"></div></div><b>${fmt(value)}</b></div>`;
  }).join('') : '<p class="disabled">No observations for these filters</p>';
}

function group(rows, field) {
  const totals = new Map();
  for (const record of rows) {
    const key = record[field];
    totals.set(key, (totals.get(key) || 0) + record.score);
  }
  // Remove floating-point noise so equal fractional credits share the same rank.
  return [...totals].map(([key, value]) => [key, Number(value.toFixed(10))])
    .sort((a, b) => b[1] - a[1]);
}

function renderTrend(rows, label) {
  const sums = new Map(group(rows, 'y'));
  const values = seasons.map(season => sums.get(season) || 0);
  const max = Math.max(1, ...values);
  const compact = window.matchMedia?.("(max-width:700px)").matches;
  const width = compact ? Math.max(240, $('trend').clientWidth) : 1040;
  const height = compact ? 200 : 260;
  const pad = compact ? 25 : 38;
  const tickStep = compact ? Math.ceil(seasons.length / 4) : 1;
  const coords = values.map((value, i) => [
    pad + i * (width - 2 * pad) / (seasons.length - 1),
    height - pad - value / max * (height - 2 * pad)
  ]);
  const path = coords.map((point, i) => (i ? 'L' : 'M') + point.join(',')).join(' ');
  $('trend').innerHTML = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${label} by season">
    <line x1="${pad}" x2="${width - pad}" y1="${height - pad}" y2="${height - pad}" stroke="#cdd2d8"/>
    <path d="${path}" stroke="#c8102e" stroke-width="3" fill="none"/>
    ${coords.map(([x, y], i) => `<circle cx="${x}" cy="${y}" r="4" fill="#c8102e"><title>${seasons[i]}: ${fmt(values[i])}</title></circle>${i % tickStep === 0 && i < seasons.length - Math.ceil(tickStep / 2) || i === seasons.length - 1 ? `<text x="${x}" y="${height - 12}" text-anchor="middle" font-size="12" fill="#5c6772">${seasons[i].slice(2)}</text>` : ''}`).join('')}</svg>`;
}

function drillRecords(records, levels, measure, split) {
  if (!records.length) return '<p class="disabled">No title records match these filters.</p>';
  const [level, ...remaining] = levels;
  if (!level) {
    return `<ul class="title-records">${records.map(record => {
      const credit = split && record.champions > 1 ? `1/${record.champions}` : fmt(record.score);
      const source = record.u.startsWith('https://') ? ` · <a href="${esc(record.u)}" target="_blank" rel="noopener">Source</a>` : '';
      return `<li>${esc(record.t)}${record.champions > 1 ? ' · shared' : ''} · ${credit} ${measure === 'Title credits' ? 'credit' : 'points'}${source}</li>`;
    }).join('')}</ul>`;
  }
  const buckets=new Map();
  for (const record of records) {
    const name=record[level];
    if (!buckets.has(name)) buckets.set(name,[]);
    buckets.get(name).push(record);
  }
  const keys = level === 'y' ? [...buckets.keys()].sort().reverse() : group(records,level).map(([name])=>name);
  return keys.map(name=>{
    const matching=buckets.get(name);
    const total=matching.reduce((sum, record)=>sum+record.score,0);
    return `<details class="title-branch" data-branch="${esc(name)}"><summary>${level === 's' ? TeamLogos.label(name) : esc(name)} <small>${fmt(total)}</small></summary>${drillRecords(matching,remaining,measure,split)}</details>`;
  }).join('');
}

function render() {
  const school = $('school').value;
  const weighted = $('metric').value === 'weighted';
  const split = !weighted && $('split-shared').checked;
  const measure = weighted ? 'Tier-weighted points' : 'Title credits';
  $('counting-rule').textContent = weighted ? 'Tier-weighted points · joint champions split points.'
    : split ? 'Title credits · joint champions split one title.'
    : 'Title credits · each joint champion gets one credit.';
  $('split-shared').disabled = weighted;
  $('share-help').textContent = weighted
    ? 'Tier-weighted points already split shared titles.'
    : 'Each co-champion gets an equal share.';
  $('sport-panel').hidden = !school;
  $('school-panel').classList.toggle('wide', !school);
  $('trend-heading').textContent = 'Season-by-season ' + measure.toLowerCase();


  const selected = Object.entries(filters).filter(([id]) => $(id).value);
  const peerRows = data.filter(record => selected.every(([id, field]) => String(record[field]) === $(id).value))
    .map(record => ({...record, score: weighted ? record.w : split ? 1 / record.champions : 1}));
  const rows = school ? peerRows.filter(record => record.s === school) : peerRows;
  exportRows = [['Season','School','Sport','Type','Tier','Measure','Credit','Source'], ...rows.map(row =>
    [row.y,row.s,row.p,row.t,row.k,measure,row.score,row.u])];
  const total = rows.reduce((sum, record) => sum + record.score, 0);
  const count = field => new Set(rows.map(record => record[field])).size;
  const stats = [[measure, total], ['Schools', count('s')], ['Sports', count('p')], ['Seasons', count('y')]];
  $('stats').innerHTML = stats.map(([label, value]) =>
    `<div class="stat"><b>${fmt(value)}</b><span>${label}</span></div>`
  ).join('');

  const peerScores = group(peerRows, 's');
  const schoolScore = peerScores.find(([name]) => name === school)?.[1];
  $('peer-context').innerHTML = school ? PeerContext.comparison({
    value: schoolScore,
    label: school + ' · ' + measure + ' · selected seasons/sports/types',
    format: fmt,
    cohorts: [{label: 'Title-winning schools under these filters', values: peerScores.map(([, value]) => value)}]
  }) + '<p class="peer-note">The peer group includes schools that won titles under these filters. Membership tenure and sports sponsored differ across schools.</p>' : '';

  plotBars('bars', group(rows, 's'));
  if (school) plotBars('sportbars', group(rows, 'p'), school);
  renderTrend(rows, measure);

  $('rows').innerHTML = drillRecords(rows, school ? ['p','y'] : ['s','p','y'], measure, split);

}

loadData().then(inventory => {
  data = addCoChampionCounts(inventory.records);
  const values = field => [...new Set(data.map(record => record[field]))].sort();
  seasons = values('y');
  options('school', values('s'), 'All schools');
  $('sport').innerHTML = DashboardOptions.markup([['', 'All sports'],
    ...values('p').map(sport => [sport, sport,
      sport.startsWith('Men’s ') || ['Baseball', 'Football', 'Wrestling'].includes(sport)
        ? 'Men’s sports' : 'Women’s sports'])
  ]);
  options('season', seasons, 'All seasons');
  options('type', values('t'), 'All types');
  const selects = document.querySelectorAll('.controls select');
  const params = new URLSearchParams(location.search);
  selects.forEach(select => ViewTools.restore(select,params.get(select.id)));
  ViewTools.restore($('split-shared'),params.get('split'));
  $('share').onclick = () => {
    const url = new URL(location.href);
    url.search = new URLSearchParams([...Array.from(selects).map(select=>[select.id,select.value]),['split',$('split-shared').checked?'1':'0']]);
    ViewTools.copy($('share'),url);
  };
  for (const [panel, datasetKey] of [['bars','titleSchool'],['sportbars','titleSport']]) {
    $(panel).onclick = event => {
      const button=event.target.closest('button');
      const name=button?.dataset[datasetKey];
      if(!name)return;
      const branches=[...$('rows').children];
      const branch=branches.find(item=>item.dataset.branch===name);
      const target=branch || branches[0];
      if(target?.tagName!=='DETAILS')return;
      target.open=true;
      target.querySelector('summary')?.focus();
      target.scrollIntoView({block:'nearest'});
    };
  }
  $('export').onclick = () => ViewTools.csv('big-ten-championships.csv',exportRows);
  selects.forEach(select => select.addEventListener('change', render));
  $('split-shared').addEventListener('change', render);
  $('reset').addEventListener('click', () => {
    selects.forEach(select => select.selectedIndex = 0);
    $('split-shared').checked = false;
    render();
  });
  render();
}).catch(error => {
  $('stats').textContent = 'Unable to load championship data: ' + error.message;
});

const chartLayout = matchMedia('(max-width:700px)');
let chartWidth = $('trend').clientWidth;
new ResizeObserver(() => {
  const width = $('trend').clientWidth;
  if (width === chartWidth) return;
  chartWidth = width;
  if (chartLayout.matches && $('trend').querySelector('svg')) render();
}).observe($('trend'));
chartLayout.addEventListener('change', () => {
  if ($('trend').querySelector('svg')) render();
});
