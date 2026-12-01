const get = id => document.getElementById(id);
const conference = get("conference");
let bigTenTeams;
const scope = get("scope");
const type = get("type");
const groupPrefix = "group:";
const calls = get("calls");
const team = get("team");
const direction = get("direction");
const unit = get("unit");
const oppositeUnit = {O: "D", D: "O", S: "S", U: "U"};
const fmt = number => number.toFixed(1);
const penaltyGroups = new Map([
  ["Pre-snap & formation", ["False Start", "Delay of Game", "Offside", "Illegal Formation", "Substitution Infraction",
    "Illegal Snap", "Illegal Shift", "Illegal Motion", "Encroachment", "Disconcerting Signals", "12 Men on the Field",
    "Illegal Participation", "Illegal Procedure"]],
  ["Personal fouls & conduct", ["Personal Foul", "Unsportsmanlike Conduct", "Face Mask", "Roughing the Passer",
    "Unnecessary Roughness", "Targeting", "Horse Collar Tackle", "Roughing the Kicker", "Roughing the Holder",
    "Tripping", "Sideline Interference"]],
  ["Holding & blocking", ["Holding", "Illegal Block", "Illegal Use of Hands", "Block Below the Waist", "Chop Block", "Clipping", "Assisting the Runner"]],
  ["Passing & receiver rules", ["Pass Interference", "Intentional Grounding", "Ineligible Downfield", "Illegal Forward Pass", "Illegal Contact"]],
  ["Kicking & returns", ["Kick Catch Interference", "Running Into Kicker", "Leaping", "Illegal Contact With Snapper"]]
]);
const groupByType = new Map([...penaltyGroups].flatMap(([label, kinds]) => kinds.map(kind => [kind, label])));
const groupFor = kind => kind === "Unclassified" ? null : groupByType.get(kind) || "Other penalties";
const labels = [...penaltyGroups.keys(), "Other penalties"];
const expanded = new Set();
let expandedType = "";
let data;
let range;
let seasonRequest = 0;
const penaltySeason = cacheSeason(async path => loadJSON(path));
let view = "teams";
let limit = 25;
let order = "rate";
let descending = true;
let sample;

function options(select, entries, fallback) {
  const previous = select.value;
  select.innerHTML = DashboardOptions.markup(entries);
  select.value = entries.some(([value]) => String(value) === previous) ? previous : fallback;
}

function empty() {
  return {total: 0, declined: 0, yards: 0, missing: 0, missingUnit: 0, missingType: 0};
}

function merge(target, source) {
  for (const key of Object.keys(target)) target[key] += source[key];
  return target;
}

function add(counts, kind, stats) {
  if (!counts.has(kind)) counts.set(kind, empty());
  merge(counts.get(kind), stats);
}

function isDrawn() {
  return view === "teams" && direction.value === "drawn";
}

function collect() {
  const drawn = isDrawn();
  const teams = new Map(data.teams.map(([id, name]) => [Number(id), {name, games: 0, counts: new Map(), log: [], detailGames: 0, detailBoxGames: 0, detailBoxCalls: 0, detailBoxYards: 0, boxGames: 0, boxCalls: 0, boxYards: 0}]));
  const players = new Map();
  const kinds = new Set();
  let games = 0;
  let unresolved = 0;
  for (const [year, gameId, members, league, penalties, skipped, box = [], detail = true, matchup = []] of data.games) {
    if (scope.value === "league" && !league) continue;
    games++;
    unresolved += skipped;
    for (const id of members) {
      const row = teams.get(id);
      row.games++;
      if (detail) row.detailGames++;
    }
    for (const [charged, count, yards] of box) {
      const id = drawn ? members.find(member => member !== charged) : charged;
      if (!members.includes(id)) continue;
      const row = teams.get(id);
      row.boxGames++;
      row.boxCalls += count;
      row.boxYards += yards;
      if (detail) {
        row.detailBoxGames++;
        row.detailBoxCalls += count;
        row.detailBoxYards += yards;
      }
    }
    for (const [charged, kind, player, declined, chargedUnit, count, yards, missing, period, clock, description] of penalties) {
      const id = drawn ? members.find(member => member !== charged) : charged;
      if (!members.includes(id)) continue;
      if (groupFor(kind)) kinds.add(kind);
      if ((calls.value === "accepted" && declined) || (calls.value === "declined" && !declined)) continue;
      const teamUnit = drawn ? oppositeUnit[chargedUnit] : chargedUnit;
      if (unit.value && unit.value !== teamUnit) continue;
      const row = teams.get(id);
      const stats = {total: count, declined: declined ? count : 0, yards, missing,
        missingUnit: teamUnit === "U" ? count : 0, missingType: kind === "Unclassified" ? count : 0};
      add(row.counts, kind, stats);
      const opponent = matchup.find(([side]) => side !== id)?.[1]
        || teams.get(members.find(side => side !== id))?.name;
      const call = {year, gameId, opponent, kind, player, declined, count, yards, missing, period, clock, description};
      if (view === "teams") row.log.push(call);
      if (drawn || !player) continue;
      const key = JSON.stringify([id, player.toLowerCase()]);
      if (!players.has(key)) players.set(key, {name: player, id, school: row.name, counts: new Map(), log: []});
      const entry = players.get(key);
      add(entry.counts, kind, stats);
      entry.log.push(call);
    }
  }
  return {teams: [...teams].filter(([, row]) => row.games), players: [...players.values()], kinds: [...kinds].sort(), games, unresolved};
}

function summarize(row, kind, category) {
  if (kind) return row.counts.get(kind) || empty();
  const total = empty();
  for (const [name, stats] of row.counts) {
    if (!category || groupFor(name) === category) merge(total, stats);
  }
  return total;
}

function usesBox(row, kind, category) {
  return view === "teams" && !kind && !category && !unit.value && calls.value !== "declined"
    && (calls.value === "all"
      ? row.detailBoxGames > 0 && row.detailBoxGames === row.detailGames
      : row.boxGames > 0 && row.boxGames === row.games);
}

function gamesFor(row, kind, category) {
  return calls.value === "accepted" && usesBox(row, kind, category) ? row.games : row.detailGames;
}

function rankingStats(row, kind, category) {
  const stats = summarize(row, kind, category);
  if (!usesBox(row, kind, category)) return stats;
  const combined = calls.value === "all";
  const total = combined ? row.detailBoxCalls + stats.declined : row.boxCalls;
  return {...stats, total, yards: combined ? row.detailBoxYards : row.boxYards, missing: 0};
}

function yardsText(stats, games = 0) {
  const value = games ? fmt(stats.yards / games) : stats.yards;
  return stats.missing ? `${value}†` : String(value);
}

function action(label, handler, attributes = {}) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = label;
  button.onclick = handler;
  for (const [name, value] of Object.entries(attributes)) button.setAttribute(name, value);
  return button;
}

function table(id, columns, rows, sorted = false) {
  const element = get(id);
  element.replaceChildren();
  const header = element.createTHead().insertRow();
  for (const [label, key] of columns) {
    const cell = document.createElement("th");
    cell.scope = "col";
    header.append(cell);
    if (sorted && key) {
      cell.append(action(label, () => {
        const index = cell.cellIndex;
        descending = TableSort.nextDirection(key === order, descending ? -1 : 1,
          ["name", "school", "rank"].includes(key) ? 1 : -1) === -1;
        order = key;
        render();
        element.tHead.rows[0].cells[index].querySelector("button").focus();
      }, {"data-sort-column": key}));
      if (key === order) cell.setAttribute("aria-sort", descending ? "descending" : "ascending");
    } else cell.textContent = label;
  }
  const body = element.createTBody();
  for (const [cells, classes] of rows) {
    const row = body.insertRow();
    row.className = classes;
    for (const value of cells) {
      const cell = row.insertCell();
      if (typeof value === "object") cell.append(value);
      else cell.textContent = value;
    }
  }
  if (!rows.length) {
    const cell = body.insertRow().insertCell();
    cell.colSpan = columns.length;
    cell.textContent = "No named players have calls under these filters.";
  }
}

function renderBreakdown(own, peers, peerGames, kinds) {
  get("mix-title").textContent = `${own.name} vs. ${conference.value} peers`;
  const metric = get("mix-metric").value;
  const yards = metric === "yards";
  const labelUnit = yards ? "yds/G" : "calls/G";
  peers = peers.filter(([, row]) => row.detailGames);
  peerGames = peers.reduce((sum, [, row]) => sum + row.detailGames, 0);
  const showTick = get("mix-tick").checked && peerGames > 0;
  const showRank = get("mix-rank").checked;
  function measure(kind, category) {
    const stats = summarize(own, kind, category);
    const peerStats = empty();
    const rates = peers.map(([, peer]) => {
      const penalty = summarize(peer, kind, category);
      merge(peerStats, penalty);
      return penalty[metric] / peer.detailGames;
    });
    return {stats, peerStats, rates, rate: stats[metric] / own.detailGames,
      benchmark: peerGames ? peerStats[metric] / peerGames : 0};
  }
  const byPeerAverage = (a, b) => b.benchmark - a.benchmark || a.name.localeCompare(b.name);
  const groups = labels.map(name => ({
    name, ...measure("", name), types: kinds.filter(kind => groupFor(kind) === name)
  })).filter(group => group.types.length).sort(byPeerAverage);
  const rows = groups.flatMap(({name, types, ...stats}) => {
    const open = expanded.has(name);
    const index = labels.indexOf(name);
    const label = action(name, () => {
      if (open) expanded.delete(name);
      else expanded.add(name);
      if (open && groupFor(expandedType) === name) expandedType = "";
      render();
      get("breakdown").querySelector("[data-group='" + index + "']").focus();
    }, {"aria-expanded": String(open), "data-group": index, class: "row-disclosure"});
    return [{label, rowClass: "group-row", ...stats}, ...(open ? types
      .map(name => ({name, ...measure(name, "")})).sort(byPeerAverage)
      .map(({name, ...stats}) => ({
        label: action(name, () => {
          expandedType = expandedType === name ? "" : name;
          render();
          [...get("breakdown").querySelectorAll("[data-play-type]")]
            .find(button => button.dataset.playType === name)?.focus();
        }, {class: "row-disclosure", "aria-expanded": String(expandedType === name), "data-play-type": name}),
        rowClass: name === type.value ? "type-row selected" : "type-row",
        ...stats
      })) : [])];
  });
  const scale = Math.max(1, Math.ceil(Math.max(0, ...rows.flatMap(row => [row.rate, row.benchmark]))));
  const directionLabel = isDrawn() ? "Penalties drawn" : "Penalties committed";
  const overlays = showTick ? " · Tick shows the peer average" : "";
  const rankNote = showRank ? " · Highest rate ranks first" : "";
  get("mix-scale").textContent = `${directionLabel} · Scale 0–${scale} ${labelUnit}${overlays}${rankNote}`;

  const chartRows = rows.map(({label, rowClass, stats, peerStats, rates, rate, benchmark}) => {
    const chart = document.createElement("div");
    const values = document.createElement("div");
    values.className = "mix-value";
    const value = document.createElement("strong");
    value.textContent = `${yards ? yardsText(stats, own.detailGames) : fmt(rate)} ${labelUnit}`;
    const count = document.createElement("small");
    count.textContent = yards ? `${yardsText(stats)} yards` : `${stats.total} calls`;
    values.append(value, count);
    if (showTick) {
      const average = document.createElement("small");
      average.className = "mix-average";
      average.textContent = `Peer avg ${yards ? yardsText(peerStats, peerGames) : fmt(benchmark)}`;
      values.append(average);
    }
    if (showRank) {
      const {rank, n, percentile} = PeerContext.stats(rate, [rate, ...rates]);
      if (rank !== null) {
        const badge = document.createElement("span");
        badge.className = "peer-badge";
        badge.textContent = `#${rank} of ${n} · ${Math.round(percentile)}%ile`;
        values.append(badge);
      }
    }
    const track = document.createElement("div");
    track.className = "mix-track";
    track.setAttribute("aria-hidden", "true");
    const fill = document.createElement("div");
    fill.className = "mix-fill";
    fill.style.width = `${100 * rate / scale}%`;
    track.append(fill);
    if (showTick) {
      const tick = document.createElement("span");
      tick.className = "mix-tick";
      tick.style.left = `${100 * benchmark / scale}%`;
      track.append(tick);
    }
    chart.append(values, track);
    return [[label, chart], rowClass];
  });
  table("breakdown", [["Penalty"], [yards ? "Yards per game" : "Calls per game"]], chartRows);
  const anchor = [...get("breakdown").querySelectorAll("[data-play-type]")]
    .find(button => button.dataset.playType === expandedType)?.closest("tr");
  if (anchor) showTeamPlays(anchor, own);
}

function closePlayerLog() {
  const panel = get("player-log");
  const expandedRow = panel.closest(".player-log-row");
  if (!expandedRow) return;
  expandedRow.previousElementSibling?.querySelector('[aria-expanded="true"]')?.setAttribute("aria-expanded", "false");
  panel.hidden = true;
  get("comparison").append(panel);
  expandedRow.remove();
}

function togglePlayerLog(button, row, kind, category) {
  const wasOpen = button.getAttribute("aria-expanded") === "true";
  closePlayerLog();
  if (wasOpen) return;
  const panel = get("player-log");
  const anchor = button.closest("tr");
  const expandedRow = document.createElement("tr");
  expandedRow.className = "player-log-row";
  anchor.after(expandedRow);
  const cell = expandedRow.insertCell();
  cell.colSpan = anchor.cells.length;
  cell.append(panel);
  panel.hidden = false;
  button.setAttribute("aria-expanded", "true");
  get("player-log-title").textContent = row.name + " · " + row.school;
  const records = row.log.filter(call => (!kind || kind === call.kind) && (!category || groupFor(call.kind) === category));
  records.sort((a, b) => b.year - a.year || Number(b.gameId) - Number(a.gameId));
  get("player-log-count").textContent = row.total + (row.total === 1 ? " call" : " calls") + " under the current filters";
  get("player-log-legacy").hidden = records.every(call => call.period !== undefined);
  table("player-log-table", [["Game"], ["Clock"], ["Call"], ["Outcome"]], playRows(records));
}

function showTeamPlays(anchor, own) {
  const row = document.createElement("tr");
  row.className = "team-play-row";
  anchor.after(row);
  const cell = row.insertCell();
  cell.colSpan = anchor.cells.length;
  const records = own.log.filter(call => call.kind === expandedType)
    .sort((a, b) => b.year - a.year || Number(b.gameId) - Number(a.gameId));
  const count = records.reduce((sum, call) => sum + call.count, 0);
  const note = document.createElement("p");
  note.textContent = count ? `${own.name} · ${count} ${count === 1 ? "call" : "calls"} · ${isDrawn() ? "Drawn from opponents" : "Committed"}`
    : `No ${expandedType.toLowerCase()} calls for ${own.name} under these filters.`;
  cell.append(note);
  if (!count) return;
  if (records.some(call => call.period === undefined)) {
    const legacy = document.createElement("p");
    legacy.textContent = "Older records may group matching calls by game.";
    cell.append(legacy);
  }
  const wrap = document.createElement("div");
  wrap.className = "table-wrap";
  const plays = document.createElement("table");
  plays.id = "team-play-table";
  plays.setAttribute("aria-label", expandedType + " plays");
  wrap.append(plays);
  cell.append(wrap);
  table("team-play-table", [["Game"], ["Clock"], ["Call"], ["Outcome"]], playRows(records, true));
}

function playRows(records, includePlayer = false) {
  return records.map(call => {
    const link = document.createElement("a");
    link.href = "https://www.espn.com/college-football/playbyplay/_/gameId/" + encodeURIComponent(call.gameId);
    link.target = "_blank";
    link.rel = "noopener";
    link.textContent = call.year + (call.opponent ? " · " + call.opponent : " · Game " + call.gameId);
    const label = includePlayer ? call.player || "Player not listed" : call.kind;
    let details = label;
    if (call.description) {
      details = document.createElement("details");
      const summary = document.createElement("summary");
      summary.textContent = label;
      const description = document.createElement("p");
      description.textContent = call.description;
      details.append(summary, description);
    }
    const period = call.period > 4 ? "OT" + (call.period - 4) : call.period > 0 ? "Q" + call.period : "";
    const outcome = call.declined ? "Declined"
      : call.missing ? (call.missing === call.count ? "Yards unavailable" : call.yards + " yd + unknown")
      : "Accepted · " + call.yards + " yd";
    return [[link, [period, call.clock].filter(Boolean).join(" ") || "—", details,
      (call.count > 1 ? call.count + " calls · " : "") + outcome], ""];
  });
}

function render() {
  closePlayerLog();
  const {teams, players, kinds, games, unresolved} = sample;
  const selected = Number(team.value);
  const category = type.value.startsWith(groupPrefix) ? type.value.slice(groupPrefix.length) : "";
  const kind = category ? "" : type.value;
  const teamView = view === "teams";
  const drawn = isDrawn();
  const statsFor = row => rankingStats(row, kind, category);
  const own = teams.find(([id]) => id === selected)?.[1];
  const peers = teams.filter(([id, row]) => id !== selected && gamesFor(row, kind, category));
  const peerGames = peers.reduce((sum, [, row]) => sum + gamesFor(row, kind, category), 0);
  const peerStats = peers.reduce((total, [, row]) => merge(total, statsFor(row)), empty());
  const overall = teams.reduce((total, [, row]) => merge(total, statsFor(row)), empty());
  const named = players.reduce((total, row) => total + statsFor(row).total, 0);
  const dated = range.values().includes(data.seasons.at(-1)) ? ` · Through ${data.asOf}` : "";
  const boxTotals = teamView && own && usesBox(own, kind, category);
  const callDetail = boxTotals ? `${overall.total} team calls · Accepted totals from box scores` : drawn ? `${overall.total} selected calls against opponents`
    : `${named} of ${overall.total} selected ${conference.value} calls name a player`;
  const unitDetail = overall.missingUnit ? ` · ${overall.missingUnit} without a unit` : "";
  const typeDetail = overall.missingType ? ` · ${overall.missingType} without a penalty type` : "";
  const boxOnly = data.games.filter(g => (scope.value !== "league" || g[3]) && g[7] === false).length;
  const coverageNote = (boxOnly ? ` · ${boxOnly} box-score-only games` : "")
    + (data.missingBox ? ` · ${data.missingBox} games in the year range lack complete box scores` : "");
  get("status").textContent = `${range.label()} · ${games} covered games${dated} · ${callDetail}${unitDetail}${typeDetail} · ${unresolved} ambiguous play rows skipped` + coverageNote;
  get("direction-filter").hidden = !teamView;
  get("player-attribution").hidden = teamView;
  get("comparison").hidden = false;
  get("mix").hidden = !teamView || !own?.detailGames;
  const title = kind || category || "All penalty types";
  get("comparison-title").textContent = drawn ? (kind || category ? `Drawn · ${title}` : "Penalties drawn") : title;
  get("benchmark").textContent = teamView
    ? own && peerGames ? `${conference.value} peers average ${fmt(peerStats.total / peerGames)} calls and ${yardsText(peerStats, peerGames)} yards per game` : ""
    : players.length ? `${fmt(named / players.length)} calls per player across ${players.length} ${conference.value} players named under the call and game filters` : "";
  const rankings = teamView
    ? teams.filter(([, row]) => gamesFor(row, kind, category)).map(([id, row]) => ({id, ...row, ...statsFor(row), games: gamesFor(row, kind, category)}))
    : players.map(row => ({...row, ...statsFor(row)}));
  for (const row of rankings) {
    row.rate = teamView ? row.total / row.games : row.total;
    row.yardsRate = teamView ? row.yards / row.games : row.yards;
  }
  for (const row of rankings) row.rank = 1 + rankings.filter(peer => peer.rate > row.rate).length;
  const rows = rankings.filter(row => teamView || (row.total && (!selected || row.id === selected)));
  rows.sort((a, b) => (descending ? -1 : 1) * (order === "name"
    ? a.name.localeCompare(b.name) : order === "school" ? a.school.localeCompare(b.school) : a[order] - b[order]) || a.name.localeCompare(b.name));
  const columns = teamView
    ? [["Team","name"], ["Games","games"], ["Calls","total"], ["Calls/G","rate"], ["Yards","yards"], ["Yds/G","yardsRate"], ["Call rank","rank"]]
    : [["Player","name"], ["Team","school"], ["Calls","total"], ["Yards","yards"], ["Peer call rank","rank"]];
  if (calls.value === "all") columns.splice(3, 0, ["Declined","declined"]);
  table("ranking", columns, rows.slice(0, teamView ? rows.length : limit).map(row => {
    const school = document.createElement("span");
    school.innerHTML = TeamLogos.label(teamView ? row.name : row.school, row.id);
    const cells = teamView
      ? [school, row.games, row.total, fmt(row.rate), yardsText(row), yardsText(row, row.games), row.rank]
      : [action(row.name, event => togglePlayerLog(event.currentTarget, row, kind, category),
        {"aria-label": `${row.name}, ${row.total} calls`, "aria-expanded": "false", "aria-controls": "player-log",
          class: "row-disclosure"}), school, row.total, yardsText(row), row.rank];
    if (calls.value === "all") cells.splice(3, 0, row.declined);
    return [cells, row.id === selected ? "selected" : ""];
  }), true);
  get("more").hidden = teamView || rows.length <= limit;
  const note = get("unattributed");
  note.hidden = !boxTotals;
  if (boxTotals) {
    const detail = summarize(own, "", "");
    const difference = value => value > 0 ? "+" + value : String(value);
    const boxCalls = calls.value === "all" ? own.detailBoxCalls : own.boxCalls;
    const boxYards = calls.value === "all" ? own.detailBoxYards : own.boxYards;
    note.textContent = `${own.name} · Unattributed difference (box score minus play-by-play): ${difference(boxCalls - (detail.total - detail.declined))} accepted calls, ${difference(boxYards - detail.yards)} yards. Negative values indicate the play-by-play recorded more.`;
  }
  if (teamView && own?.detailGames) renderBreakdown(own, peers, peerGames, kinds);
}

function refresh() {
  sample = collect();
  const previous = type.value;
  type.replaceChildren(new Option("All groups and types", ""));
  for (const category of [...labels].sort((a, b) => a.localeCompare(b))) {
    const kinds = sample.kinds.filter(kind => groupFor(kind) === category);
    if (!kinds.length) continue;
    const section = document.createElement("optgroup");
    section.label = category;
    section.append(new Option("All " + category.toLowerCase(), groupPrefix + category),
      ...kinds.map(kind => new Option(kind, kind)));
    type.append(section);
  }
  if ([...type.options].some(option => option.value === previous)) type.value = previous;
  const schools = sample.teams.map(([id, row]) => [id, row.name]);
  options(team, view === "teams" ? schools : [["", "All teams"], ...schools], view === "teams" ? (schools.some(([id]) => id === 120) ? "120" : String(schools[0]?.[0] ?? "")) : "");
  limit = 25;
  render();
}

for (const [name, button] of [["teams", get("teams-view")], ["players", get("players-view")]]) {
  button.onclick = () => {
    if (view === name || !data?.games) return;
    view = name;
    order = name === "teams" ? "rate" : "total";
    descending = true;
    team.value = "";
    for (const value of ["teams", "players"]) get(`${value}-view`).setAttribute("aria-pressed", String(value === view));
    refresh();
  };
}
for (const select of [scope, calls, direction, unit]) select.onchange = () => {
  if (!data?.games) return;
  if (order === "declined" && calls.value !== "all") order = "rate";
  refresh();
};
type.onchange = () => {
  if (!data?.games) return;
  if (type.value) {
    const category = type.value.startsWith(groupPrefix) ? type.value.slice(groupPrefix.length) : groupFor(type.value);
    if (category) expanded.add(category);
  }
  limit = 25;
  render();
};
team.onchange = () => { if (data?.games) { limit = 25; render(); } };
get("more").onclick = () => { limit += 25; render(); };
for (const id of ["mix-metric", "mix-tick", "mix-rank"]) get(id).onchange = () => { if (sample) render(); };

async function loadJSON(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`${path} HTTP ${response.status}`);
  return response.json();
}

function combinePowerFour(shards) {
  const teams = new Map();
  const games = new Map();
  const missing = new Set();
  for (const shard of shards) {
    for (const [id, name] of shard.teams) teams.set(Number(id), name);
    for (const id of shard.missingBox ?? []) missing.add(String(id));
    for (const game of shard.games) {
      const id = String(game[1]);
      const prior = games.get(id);
      if (!prior) {
        games.set(id, game);
        continue;
      }
      const detail = (prior[7] ?? true) ? prior : game;
      const merged = [...detail];
      merged[2] = [...new Set([...prior[2], ...game[2]])];
      merged[3] = prior[3] || game[3];
      merged[6] = [...new Map([...(prior[6] ?? []), ...(game[6] ?? [])]
        .map(box => [box[0], box])).values()];
      games.set(id, merged);
    }
  }
  return {
    teams: [...teams].sort((a, b) => a[1].localeCompare(b[1])),
    games: [...games.values()],
    missingBox: [...missing].filter(id => !games.has(id)).length
  };
}

async function loadPenalties() {
  const request = ++seasonRequest;
  data.games = null;
  get("comparison").hidden = true;
  get("mix").hidden = true;
  get("status").textContent = "Loading penalty data…";
  try {
    const cohort = conference.value;
    const allPower = cohort === "Power Four";
    const conferences = allPower ? ["Big Ten", "ACC", "Big 12", "SEC"] : [cohort];
    const shards = await Promise.all(range.values().flatMap(year => conferences.map(async league => {
      const file = league === "Big Ten" ? "penalties" : "penalties-" + league.replace(" ", "");
      const payload = await penaltySeason(`seasons/${year}/${file}.json?v=${data.historyRevision}`);
      return league === "Big Ten" ? {teams: bigTenTeams, games: payload} : payload;
    })));
    if (request !== seasonRequest) return;
    const payload = allPower ? combinePowerFour(shards) : {
      teams: shards[0].teams, games: shards.flatMap(s => s.games),
      missingBox: shards.reduce((count, s) => count + (s.missingBox?.length ?? 0), 0)
    };
    Object.assign(data, payload);
    refresh();
  } catch (error) {
    if (request !== seasonRequest) return;
    console.error(error);
    get("status").textContent = "Penalty data could not be loaded. Change the season or reload to try again.";
  }
}

loadJSON("coverage.json?v=player-log").then(coverage => {
  data = coverage;
  bigTenTeams = coverage.teams;
  get("conference-filter").hidden = coverage.historyRevision < 4;
  conference.onchange = loadPenalties;
  range = seasonRange(data.seasons.filter(year => year >= 2014), loadPenalties);
  return loadPenalties();
}).catch(error => {
  console.error(error);
  get("status").textContent = "Season coverage could not be loaded. Reload the page to try again.";
});
