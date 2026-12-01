'use strict';
const app = document.getElementById('app');
const isOdds = document.body.dataset.view === 'odds';
const POWER_FOUR = new Set(['ACC', 'Big Ten', 'Big 12', 'SEC']);
const escapeHtml = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
function format(value, type = 'number') {
  if (value === null || value === undefined || value === '') return '—';
  if (type === 'text') return escapeHtml(value);
  const number = Number(value);
  if (!Number.isFinite(number)) return escapeHtml(value);
  if (type === 'rating') return number.toLocaleString('en-US', {minimumFractionDigits:3, maximumFractionDigits:5});
  if (type === 'percent') return number.toLocaleString('en-US', {style:'percent',maximumFractionDigits:1});
  if (type === 'money-rounded') {
    const rounded = Math.sign(number) * Math.round(Math.abs(number) / 100000) * 100000;
    return (rounded || 0).toLocaleString('en-US', {style:'currency', currency:'USD', notation:'compact', maximumFractionDigits:1});
  }
  if (type === 'money') return number.toLocaleString('en-US', {style:'currency',currency:'USD',maximumFractionDigits:0});
  return number.toLocaleString('en-US', {maximumFractionDigits:type === 'integer' ? 0 : 1, minimumFractionDigits:type === 'number' ? 1 : 0});
}
function scoreCell(value, overall) {
  const score = Number(value);
  const available = value !== null && value !== undefined && value !== '' && Number.isFinite(score);
  const distance = Math.min(50, Math.abs(score - 50));
  const scale = available ? ` data-score-tone="${score >= 50 ? 'high' : 'low'}" style="--score-tint:${2 * distance}%"` : '';
  return `<td class="number score-cell${overall ? ' job-score' : ''}"${scale}>${format(value, 'integer')}</td>`;
}
function buyoutLabel(row) {
  return row.dismissal_buyout?.amount_is_lower_bound ? escapeHtml(row.dismissal_buyout.display) : format(row.dismissal_buyout?.amount_usd,'money');
}
function tier(value) { return `<span class="tier t${Number(value)}">Tier ${Number(value)}</span>`; }
function sourceLinks(value) {
  const urls = [...new Set(String(value || '').match(/https?:\/\/[^\s|;<>"\[\]]+/g) || [])];
  return urls.map((url, index) => `<a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">Source ${index + 1}</a>`).join(' · ');
}
function options(values) { return values.map(value => `<option>${escapeHtml(value)}</option>`).join(''); }
const frameworkMetrics = {
  'Football resources': ['evidence_football_spending', 'evidence_football_payroll', 'evidence_roster_estimate', 'evidence_contributions'],
  'Recruiting geography': ['evidence_recruits_local', 'evidence_recruits_regional', 'evidence_recruits_adjusted',
    'evidence_hs_rank', 'evidence_transfer_rank'],
  'Conference and realignment': ['conference', 'evidence_conference_revenue'],
  'Fans and tradition': ['evidence_attendance', 'evidence_ticket_sales'],
  'Competitive ceiling': ['evidence_sp_rank', 'evidence_historical_srs_rank']
};
const previousGroups = {
  Finance:'Football resources', 'Roster spending':'Football resources', Recruiting:'Recruiting geography',
  'Fan support':'Fans and tradition', Performance:'Competitive ceiling'
};
const compareGroup = 'Compare schools';
const defaultSchools = ['Maryland', 'Rutgers', 'Virginia Tech'];

async function start() {
  const evidencePromise = isOdds ? null : fetch('ranking-evidence.json?v=athletic-estimates').then(response => {
    if (!response.ok) throw new Error('Ranking evidence request failed');
    return response.json();
  });
  const response = await fetch(isOdds ? 'odds.json?v=20261127-boards' : 'rankings.json');
  if (!response.ok) throw new Error('Data request failed');
  const data = await response.json();
  const evidence = await evidencePromise;
  const panel = new Map((data.panel || []).map(row => [row.school, row]));
  const rows = isOdds ? data.rows.filter(row => POWER_FOUR.has(row.conference)) : data.programs.map(program => {
    const observations = evidence.schools[program.school] || {};
    const values = Object.fromEntries(Object.entries(observations).map(([key, entry]) => [key, entry.value]));
    return {...panel.get(program.school), ...program, ...values, observations};
  });
  const p4 = rows.filter(row => String(row.p4_2026).toLowerCase() === 'true');
  const g6 = rows.filter(row => String(row.p4_2026).toLowerCase() === 'false' && row.conference !== 'Independent');
  let group = 'Overview';
  let comparing = false;
  let sortKey = isOdds ? 'dec7_probability_pct' : 'rank';
  let ascending = !isOdds;
  const metricIndex = new Map((data.metrics || []).map(metric => [metric.key, metric]));
  for (const metric of evidence?.metrics || []) metricIndex.set(metric.key, metric);
  metricIndex.set('conference', {key:'conference', format:'text', label:'Conference affiliation', definition:'Current football membership'});
  if (!isOdds) metricIndex.set('score', {...metricIndex.get('score'), format:'integer'});
  const componentKeys = ['resources_score','recruiting_score','conference_score','fans_score','ceiling_score'];
  const componentLabels = ['Resources', 'Recruiting', 'Conference score', 'Fans & tradition', 'Competitive ceiling'];
  (data.weights || []).forEach(([label,weight],i)=>metricIndex.set(componentKeys[i],{
    key:componentKeys[i], label:componentLabels[i], format:'integer', definition:label+' · '+weight+'% of overall score'
  }));
  const isScore = key => key === 'score' || componentKeys.includes(key);
  const framework = isOdds ? '' : '<fieldset class="framework dashboard-view-switch"><legend>Ranking category</legend>'+
    '<button type="button" data-group="Overview">Overview</button>'+data.weights.map(([label,weight])=>
      '<button type="button" data-group="'+escapeHtml(label)+'">'+escapeHtml(label)+' <small>'+weight+'%</small></button>').join('')+
    '</fieldset><p id="framework-note" class="count"></p>';
  const controls = isOdds
    ? `<label>Checkpoint<select id="checkpoint"><option value="dec7_probability_pct">December 7, 2026</option><option value="feb1_probability_pct">February 1, 2027</option></select></label>
       <label>Openings<select id="status"><option value="">All tracked situations</option><option value="Announced departure">Announced departures</option><option value="Forecast">Forecasts</option></select></label>
       <label>Minimum odds<select id="minimum-odds"><option value="5">5% or higher</option><option value="0">All odds</option></select></label>`
    : `<label>Find a program<input id="search" type="search" placeholder="School or coach" autocomplete="off"></label><label>Conference<select id="conference"><option value="">All conferences</option>${options([...new Set(rows.map(row=>row.conference))].sort())}</select></label><label>Job tier<select id="tier"><option value="">All tiers</option>${[...new Set(rows.map(r=>r.tier))].sort((a,b)=>a-b).map(n=>`<option value="${n}">Tier ${n}</option>`).join('')}</select></label>`;
  const tabs = isOdds ? '' : `<div class="ranking-tabs dashboard-view-switch" role="tablist" aria-label="Program rankings views">
    <button id="rankings-tab" type="button" role="tab" aria-controls="rankings-panel">Rankings</button>
    <button id="compare-tab" type="button" role="tab" aria-controls="compare-panel">Compare schools</button>
  </div>`;
  const rankingPanel = isOdds ? '' : '<section id="rankings-panel" role="tabpanel" aria-labelledby="rankings-tab">';
  app.innerHTML = `${tabs}${isOdds ? `<div class="tools dashboard-fields" id="ranking-filters">${controls}</div>` : ''}<div class="tools"><button id="reset-view" class="dashboard-action" type="button">Reset filters</button><button id="share-view" class="dashboard-action" type="button">Copy view link</button><button id="export-view" class="dashboard-action" type="button">Download filtered data</button></div>${rankingPanel}${framework}${isOdds ? '' : `<div class="tools dashboard-fields" id="ranking-filters">${controls}</div>`}<p id="snapshot" class="count" hidden></p><p id="count" class="count" aria-live="polite"></p><div class="table-wrap" id="ranking-table"><table><thead id="head"></thead><tbody id="body"></tbody></table></div><section id="detail" class="detail" hidden aria-live="polite"></section>${isOdds ? '' : '</section><section id="compare-panel" role="tabpanel" aria-labelledby="compare-tab" hidden></section>'}<div class="download">${isOdds ? '<a href="departure_odds.csv" download>Odds CSV</a>' : '<a href="program_rankings.csv" download>Rankings CSV</a><a href="program_inputs.csv" download>All program inputs</a><a href="supporting_data.zip" download>Supporting source tables</a><a href="source_registry.csv" download>Source registry</a>'}</div><div class="notes">${isOdds ? '<p>Announced departures are shown at 100%. The February checkpoint includes later potential departures. The change column uses the latest saved forecast available on the two-week reference date. A dash means no comparable baseline. This dashboard covers tracked situations in the ACC, Big Ten, Big 12 and SEC.</p><p>Buyout estimates represent the school’s gross head-coach dismissal obligation. Click a school for the assessment and contract notes. Reporting dates and confidence vary.</p>' : '<p>Rankings and tiers are subjective judgments informed by source observations and calculated comparisons. Reported estimates retain their uncertainty. Each rank uses the five published category scores and weights. See the <a href="../../projects/program-rankings.html" target="_top">ranking methodology</a> for the framework and limitations.</p><p>Evidence averages use the available years shown for each school. Dollar figures use the College Athletics Spending Index and are expressed in FY2025 athletics-cost dollars, rounded to the nearest $100,000. Football spending uses one reporting series per school. <a href="../../projects/finance.html" target="_top">Athletics financials</a></p><details><summary>Data quality and source coverage</summary><p><a href="data_quality.md" target="_blank">Phase 4 validation and limitations</a></p><p>The supporting download contains normalized source tables, the data dictionary, field coverage, provenance, and conflicts. Each source retains its reporting year, unit, and definition.</p></details>'}</div>`;
  const filterIds = isOdds ? ['checkpoint','status','minimum-odds'] : ['search','conference','tier'];
  const params = new URLSearchParams(location.search);
  const schoolRows = new Map(rows.map(row=>[row.school,row]));
  const schoolOptions = isOdds ? '' : DashboardOptions.markup([...schoolRows.values()]
    .map(row => [row.school, row.school, row.conference || 'Other schools']));
  const comparePanel = document.getElementById('compare-panel');
  if (comparePanel) {
    comparePanel.innerHTML = `<div class="tools compare-pickers dashboard-fields">${Array.from({length:4}, (_,i)=>`
      <label>School ${i+1}<select><option value="">Choose a school</option>${schoolOptions}</select></label>`).join('')}</div>
      <p id="compare-count" class="count" aria-live="polite"></p>
      <div class="table-wrap comparison-table" id="compare-table" role="region" aria-label="Side-by-side program metrics" tabindex="0"></div>`;
  }
  const tabButtons = [...app.querySelectorAll('[role="tab"]')];
  const schoolPickers = [...(comparePanel?.querySelectorAll('select') || [])];
  const savedSchools = params.has('school') ? params.getAll('school') : defaultSchools;
  const validSchools = [...new Set(savedSchools.filter(school=>schoolRows.has(school)))];
  schoolPickers.forEach((picker,i)=>{
    picker.value = validSchools[i] || '';
    picker.onchange = renderComparison;
  });
  const defaults = Object.fromEntries(filterIds.map(id=>[id,document.getElementById(id).value]));
  for(const id of filterIds)ViewTools.restore(document.getElementById(id),params.get(id));
  if(isOdds)sortKey=document.getElementById('checkpoint').value;
  else {
    const savedGroup = params.get('group');
    comparing = params.get('view') === 'compare' || savedGroup === compareGroup;
    group = Object.hasOwn(frameworkMetrics, savedGroup) ? savedGroup : Object.hasOwn(previousGroups, savedGroup) ? previousGroups[savedGroup] : 'Overview';
  }
  let exportRows = [];
  document.getElementById('reset-view').onclick=()=>{
    for(const id of filterIds)document.getElementById(id).value=defaults[id];
    schoolPickers.forEach((picker,i)=>{picker.value=defaultSchools[i] || '';});
    if (!comparing) group='Overview';
    sortKey=isOdds?defaults.checkpoint:'rank';ascending=!isOdds;
    document.getElementById('detail').hidden=true;render();
  };
  document.getElementById('share-view').onclick=()=>{
    const url=new URL(location.href);
    const view = new URLSearchParams(filterIds.map(id=>[id,document.getElementById(id).value]));
    if (!isOdds && group !== 'Overview') view.set('group', group);
    if (comparing) {
      view.set('view', 'compare');
      const selected = schoolPickers.map(picker=>picker.value).filter(Boolean);
      for (const school of selected.length ? selected : ['']) view.append('school', school);
    }
    url.search = view;
    ViewTools.copy(document.getElementById('share-view'),url);
  };
  document.getElementById('export-view').onclick=()=>ViewTools.csv(isOdds?'departure-odds-filtered.csv':comparing?'program-comparison.csv':'program-rankings-filtered.csv',exportRows);
  function selectedMetrics(category = group) {
    const index = (data.weights || []).findIndex(([label])=>label===category);
    const keys = index < 0 ? ['score',...componentKeys] : [componentKeys[index],...frameworkMetrics[category]];
    return keys
      .map(key => metricIndex.get(key)).filter(Boolean);
  }
  function metricPeers(row,metric) {
    const groups=[{label:'Ranked-program sample',shortLabel:'Overall',members:rows},
      {label:'Power Four',shortLabel:'P4',members:p4},
      {label:'Group of Six',shortLabel:'G6',members:g6},
      {label:row.conference+' (current membership)',members:rows.filter(x=>x.conference===row.conference)}];
    const source = row.observations[metric.key]?.source;
    const sameSource = member => !source || member.observations[metric.key]?.source === source;
    const comparison={value:row[metric.key],lower:metric.key.includes('rank'),format:v=>format(v,metric.format),label:metric.label+' · '+metric.definition,
      cohorts:groups.map(g=>({label:g.label,shortLabel:g.shortLabel,values:g.members.filter(sameSource).map(x=>x[metric.key]),includesSelected:g.members.some(x=>x.school===row.school&&sameSource(x))}))};
    return PeerContext.badges(comparison)+'<details class="dashboard-disclosure"><summary>Peer details</summary>'+PeerContext.comparison(comparison)+'</details>';
  }
  function metricValue(row, metric) {
    const reported = row.observations[metric.key]?.reported;
    return reported ? escapeHtml(reported) : format(row[metric.key], metric.format);
  }
  function exportValue(row, key) {
    return row.observations[key]?.reported ?? row[key];
  }
  const isMoney = metric => metric.format?.startsWith('money');
  function metricCell(row, metric, comparison = false) {
    if (isScore(metric.key)) return scoreCell(row[metric.key], metric.key === 'score');
    const observation = row.observations[metric.key];
    let note = '';
    if (observation) {
      const labelSource = ['evidence_football_spending', 'evidence_conference_revenue', 'evidence_roster_estimate'].includes(metric.key);
      const period = observation.years.length === 1 ? String(observation.years[0]) : observation.years.length+' yrs';
      if (comparison || metric.key === 'evidence_conference_revenue' || observation.reported) {
        note = `<small class="observation-period" title="${observation.years.join(', ')}">${period}${labelSource ? ' · '+escapeHtml(observation.source) : ''}</small>`;
      }
    }
    return `<td class="${metric.format==='text'?'':isMoney(metric)?'number':'number centered-number'}">${metricValue(row,metric)}${note}</td>`;
  }
  function programMetric(row, metric) {
    if (metric.key === 'conference') {
      return `<div class="metric">${metric.label}<strong>${format(row.conference,'text')}</strong><small>Media revenue, playoff access, and league stability inform the editorial assessment.</small></div>`;
    }
    const sources = data.provenance.filter(p=>p.school === row.school && p.metric === metric.key);
    const provenance = sources.map(p=>`<div class="source">${escapeHtml(p.observation_year || p.period || '')} · ${escapeHtml(p.confidence || 'Confidence unclassified')}<br>${escapeHtml(p.definition || metric.definition)}${p.completeness ? '<br>Completeness '+escapeHtml(p.completeness) : ''}<br>${sourceLinks(p.source_urls || p.sources)}</div>`).join('');
    const observation = row.observations[metric.key];
    const averageSource = metric.url
      ? observation
        ? `<p>${escapeHtml(observation.source)} · Years used: ${observation.years.join(', ')}. <a href="${escapeHtml(observation.url || metric.url)}" target="_blank" rel="noopener">Source data</a></p>`
        : '<p>No qualifying source observations in the selected window.</p>'
      : '';
    const estimates = observation?.alternatives?.map(entry=>`<p><strong>${escapeHtml(entry.reported)}</strong> <a href="${escapeHtml(entry.url)}" target="_blank" rel="noopener">${escapeHtml(entry.source)}</a>${entry.note ? ' · '+escapeHtml(entry.note) : ''}</p>`).join('');
    return `<div class="metric">${escapeHtml(metric.label)}<strong>${metricValue(row,metric)}</strong>${metric.key === 'evidence_roster_estimate' ? '' : metricPeers(row,metric)}<details><summary>Definition and sources</summary><p>${escapeHtml(metric.definition)}</p>${estimates || averageSource || provenance || '<p>See the supporting tables for source coverage.</p>'}</details></div>`;
  }
  function showDetail(row) {
    const detail = document.getElementById('detail');
    detail.hidden = false;
    let content = `<div class="details-head"><h2>${TeamLogos.label(row.school)}</h2>${tier(row.tier)}<button id="close" aria-label="Close program details">Close</button></div><p>#${row.rank} · ${escapeHtml(row.conference)}</p>`;
    if (isOdds) {
      content += `<p><strong>${escapeHtml(row.coach)}</strong> · ${escapeHtml(row.status)}${row.incoming_hire_announced ? ` · Hired ${escapeHtml(row.incoming_hire_announced)}` : ''}</p><div class="metric-grid"><div class="metric">December 7<strong>${row.dec7_probability_pct}%</strong></div><div class="metric">February 1<strong>${row.feb1_probability_pct}%</strong></div><div class="metric">Dismissal buyout estimate<strong>${buyoutLabel(row)}</strong></div></div>${row.two_week_change_pp == null ? '' : `<p><strong>${Number(row.two_week_change_pp)>0?'+':''}${format(row.two_week_change_pp,'number')} percentage points</strong> in December 7 odds since the ${escapeHtml(row.two_week_baseline_source_date || data.comparison_source_date)} forecast.</p>`}<details><summary>What changed and sources</summary><p>${escapeHtml(row.research_note)}</p><p>${sourceLinks(row.research_source)}</p></details>${PeerContext.comparison({value:row.dismissal_buyout.amount_usd,label:'Dismissal buyout estimate · mixed reporting dates; estimates, not synchronized contract valuations',format:v=>format(v,'money'),cohorts:[{label:'Tracked situations ('+rows.length+')',values:rows.map(x=>x.dismissal_buyout.amount_usd)},{label:row.conference+' tracked situations',values:rows.filter(x=>x.conference===row.conference).map(x=>x.dismissal_buyout.amount_usd)}]})}<details><summary>Buyout notes</summary><p>${escapeHtml(row.dismissal_buyout.notes)}</p><p>${escapeHtml(row.dismissal_buyout.applicable_date_or_period)}</p><p>${sourceLinks(row.dismissal_buyout.source_url)}</p></details>`;
    } else {
      content += data.weights.map(([label, weight, definition],i) => `<details class="framework-detail"${label===group?' open':''}>
        <summary>${escapeHtml(label)} <span>${format(row[componentKeys[i]],'integer')} / 100 · ${weight}% weight</span></summary>
        <p class="count">${escapeHtml(definition)}.</p>
        <div class="metric-grid">${selectedMetrics(label).map(metric=>programMetric(row,metric)).join('')}</div>
      </details>`).join('');
      content += '<p class="count"><a href="program_inputs.csv" download>Download alternate ratings, attendance periods, payroll sources, and other inputs</a></p>';
      const coverage = data.coverage.filter(c=>c.school===row.school);
      if (coverage.length) content += '<details><summary>October field-level source coverage</summary><div class="table-wrap"><table><thead><tr><th>Source family</th><th>Usable metric slots</th><th>Completeness</th></tr></thead><tbody>' + coverage.map(c=>`<tr><td>${escapeHtml(c.source_family)}</td><td>${c.observed_usable_metric_slots} / ${c.eligible_metric_slots}</td><td>${c.field_completeness_percent}%</td></tr>`).join('') + '</tbody></table></div></details>';
    }
    detail.innerHTML = content;
    document.getElementById('close').onclick = ()=>{detail.hidden = true;};
    detail.scrollIntoView({behavior:'smooth',block:'start'});
  }
  function renderComparison() {
    const selected = schoolPickers.map(picker=>picker.value).filter(Boolean);
    for (const picker of schoolPickers) {
      for (const option of picker.options) {
        option.disabled = Boolean(option.value && option.value !== picker.value && selected.includes(option.value));
      }
    }
    const programs = selected.map(school=>schoolRows.get(school));
    const table = document.getElementById('compare-table');
    document.getElementById('compare-count').textContent = programs.length === 0
      ? 'Choose schools to see their category scores and supporting data.'
      : `${programs.length} of 4 schools selected · A dash indicates unavailable data.`;
    table.hidden = programs.length === 0;
    exportRows = [['Category', 'Metric', 'Definition', ...selected]];
    if (!programs.length) {
      table.innerHTML = '';
      return;
    }
    const metricRow = (category, metric) => {
      const {key, label, definition = ''} = metric;
      exportRows.push([category, label, definition, ...programs.map(row=>exportValue(row,key))]);
      return `<tr${componentKeys.includes(key) ? ' class="category-score"' : ''}><th scope="row">${escapeHtml(label)}${definition ? `<small>${escapeHtml(definition)}</small>` : ''}</th>${
        programs.map(row=>metricCell(row,metric,true)).join('')}</tr>`;
    };
    const overview = [
      {key:'rank',label:'FBS rank',format:'integer'}, {key:'tier',label:'Job tier',format:'integer'},
      metricIndex.get('score')
    ];
    const summary = overview.map(metric=>metricRow('Overview',metric)).join('');
    const categories = data.weights.map(([label, weight],i)=>{
      const metrics = [componentKeys[i], ...frameworkMetrics[label]].map(key=>metricIndex.get(key));
      metrics[0] = {...metrics[0], label:'Category score', definition:'Out of 100'};
      return `<tbody><tr class="comparison-category"><th scope="rowgroup" colspan="${programs.length+1}">${escapeHtml(label)} <small>${weight}% weight</small></th></tr>${
        metrics.map(metric=>metricRow(label,metric)).join('')}</tbody>`;
    });
    const header = programs.map(row=>`<th scope="col">${TeamLogos.label(row.school)}</th>`).join('');
    table.innerHTML = `<table><thead><tr><th scope="col">Program metric</th>${header}</tr></thead><tbody>${summary}</tbody>${categories.join('')}</table>`;
  }
  function render() {
    if (!isOdds) {
      comparePanel.hidden = !comparing;
      document.getElementById('rankings-panel').hidden = comparing;
      tabButtons.forEach((button, index) => {
        const selected = comparing === (index === 1);
        button.setAttribute('aria-selected', String(selected));
        button.tabIndex = selected ? 0 : -1;
      });
      document.querySelectorAll('[data-group]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.group===group)));
      document.getElementById('export-view').textContent = comparing ? 'Download comparison' : 'Download filtered data';
      document.getElementById('framework-note').textContent = group === 'Overview'
          ? 'Scores are out of 100. Red indicates lower scores and green indicates higher scores.'
          : data.weights.find(([label])=>label===group)[2]+'.';
      if (comparing) {
        renderComparison();
        return;
      }
    }
    const checkpoint = isOdds ? document.getElementById('checkpoint').value : '';
    let filtered;
    if (isOdds) {
      const status = document.getElementById('status').value;
      const minimumOdds = Number(document.getElementById('minimum-odds').value);
      filtered = rows.filter(row => (!status || row.status === status) && row[checkpoint] >= minimumOdds);
    } else {
      const query = document.getElementById('search').value.toLowerCase().trim();
      const conference = document.getElementById('conference').value;
      const chosenTier = document.getElementById('tier').value;
      filtered = rows.filter(row => (row.school + ' ' + (row.coach || '')).toLowerCase().includes(query)
        && (!conference || row.conference === conference)
        && (!chosenTier || row.tier === Number(chosenTier)));
    }
    const metrics = isOdds ? [] : selectedMetrics();
    const snapshot=document.getElementById('snapshot');
    snapshot.hidden=!isOdds;
    if(isOdds)snapshot.textContent='Odds snapshot '+data.as_of+(checkpoint==='dec7_probability_pct'?' · Change compares with '+data.comparison_reference_date+' using the '+data.comparison_source_date+' saved forecast.':'');
    filtered.sort((a,b)=>{
      const left = a[sortKey], right = b[sortKey];
      if (left === '' || left == null) return right === '' || right == null ? 0 : 1;
      if (right === '' || right == null) return -1;
      const difference = Number.isFinite(Number(left)) && Number.isFinite(Number(right)) ? Number(left)-Number(right) : String(left).localeCompare(String(right));
      return (ascending ? difference : -difference) || a.rank-b.rank;
    });
    const exportMetrics = metrics.filter(metric=>metric.key!=='conference');
    document.getElementById('ranking-table').classList.toggle('ranking-overview', !isOdds && group === 'Overview');
    exportRows = isOdds
      ? [['Program','Coach','Status','Checkpoint','Departure odds (%)','Buyout estimate','Snapshot','Change (pp)','Comparison source date'],
        ...filtered.map(row=>[row.school,row.coach,row.status,document.getElementById('checkpoint').selectedOptions[0].text,
          row[checkpoint],row.buyout_sort,data.as_of,checkpoint==='dec7_probability_pct'?row.two_week_change_pp:null,
          checkpoint==='dec7_probability_pct'?data.comparison_source_date:null])]
      : [['Rank','Program','Conference','Tier',...exportMetrics.map(metric=>metric.definition ? metric.label+' ('+metric.definition+')' : metric.label)],
        ...filtered.map(row=>[row.rank,row.school,row.conference,row.tier,...exportMetrics.map(metric=>exportValue(row,metric.key))])];
    const header = (key,label,definition='',className='')=>`<th scope="col" class="${className}"${sortKey===key?' aria-sort="'+(ascending?'ascending':'descending')+'"':''}><button type="button" data-sort="${key}" data-sort-column>${escapeHtml(label)}</button>${definition?'<small>'+escapeHtml(definition)+'</small>':''}</th>`;
    let columns = header('school','School')+header('rank','Rank','','centered-number rank-column')+header('tier','Job tier','','centered-number tier-column');
    if (isOdds) columns = header('school','Program')+header(checkpoint,'Departure odds')+header('coach','Coach')+header('tier','Job tier')+header('buyout_sort','Buyout estimate')+(checkpoint==='dec7_probability_pct'?header('change_sort','Two-week change', 'Reference: '+data.comparison_reference_date+' · Saved forecast: '+data.comparison_source_date):'');
    else columns += metrics.map(m=>header(m.key,m.label,group==='Overview'?'':m.definition,isScore(m.key) ? 'score-column' : isMoney(m) ? 'money-column' : 'metric-column'+(m.format==='text' ? '' : ' centered-number'))).join('');
    document.getElementById('head').innerHTML = '<tr>'+columns+'</tr>';
    document.getElementById('body').innerHTML = filtered.map(row=>{
      const school = `<button class="school" data-school="${escapeHtml(row.school)}">${TeamLogos.label(row.school)}</button>`;
      if (isOdds) {
        const probability = row[checkpoint];
        const delta = row.two_week_change_pp;
        return `<tr><td>${school}<div class="status">${escapeHtml(row.status)}${row.incoming_hire_announced ? `<span class="incoming-hire">Hired ${escapeHtml(row.incoming_hire_announced)}</span>` : ''}</div></td><td class="bar-cell"><div class="bar-line"><div class="bar-track"><div class="bar-fill" style="width:${probability}%;background:${probability===100?'#c74445':probability>=30?'#d47136':probability>=10?'#c7a63e':'#4a8876'}"></div></div><strong>${format(probability)}%</strong></div></td><td>${escapeHtml(row.coach)}</td><td>${tier(row.tier)}</td><td class="number">${buyoutLabel(row)}</td>${checkpoint==='dec7_probability_pct'?'<td class="number delta">'+(delta == null ? '—' : (delta > 0 ? '+' : '') + format(delta) + ' pp')+'</td>':''}</tr>`;
      }
      return `<tr><td>${school}</td><td class="number centered-number">${row.rank}</td><td class="centered-number">${tier(row.tier)}</td>${metrics.map(metric=>metricCell(row,metric)).join('')}</tr>`;
    }).join('') || '<tr><td colspan="10">No matching programs.</td></tr>';
    document.getElementById('count').textContent = filtered.length+' of '+rows.length+(isOdds?' tracked situations':' ranked programs')+' · Click a school for sources and detail';
    document.querySelectorAll('[data-sort]').forEach(button=>button.onclick=()=>{
      const next = button.dataset.sort;
      if(next===sortKey) ascending=!ascending;
      else {sortKey=next;ascending=next!==checkpoint && !isScore(next);}
      render();
    });
    document.querySelectorAll('[data-school]').forEach(button=>button.onclick=()=>showDetail(rows.find(row=>row.school===button.dataset.school)));
  }
  rows.forEach(row=>{row.buyout_sort=row.dismissal_buyout?.amount_usd;row.change_sort=row.two_week_change_pp;});
  if (isOdds) {
    document.getElementById('minimum-odds').onchange = render;
    document.getElementById('status').onchange = render;
    document.getElementById('checkpoint').onchange = () => {
      sortKey = document.getElementById('checkpoint').value;
      ascending = false;
      render();
    };
  } else {
    tabButtons.forEach((button, index) => {
      button.onclick = () => {
        comparing = index === 1;
        render();
      };
      button.onkeydown = event => {
        if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
        event.preventDefault();
        const next = tabButtons[event.key === 'Home' ? 0 : event.key === 'End' ? 1 : 1 - index];
        next.click();
        next.focus();
      };
    });
    document.getElementById('search').oninput = render;
    for (const id of ['conference', 'tier']) document.getElementById(id).onchange = render;
    document.querySelectorAll('[data-group]').forEach(button=>button.onclick = () => {
      group = button.dataset.group;
      sortKey = 'rank';
      ascending = true;
      document.getElementById('detail').hidden = true;
      render();
    });
  }
  render();
  app.setAttribute('aria-busy','false');
}
start().catch(()=>{app.innerHTML='<p class="error">The dashboard data could not load. Reload the page or use the CSV download.</p><p><a href="'+(isOdds?'departure_odds.csv':'program_inputs.csv')+'">Download data</a></p>';app.setAttribute('aria-busy','false');});
