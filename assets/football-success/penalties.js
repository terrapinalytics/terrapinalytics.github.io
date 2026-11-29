const get = id => document.getElementById(id);
const season = get("season");
const scope = get("scope");
const type = get("type");
const team = get("team");
const fmt = number => number.toFixed(2);
let data;
let view = "teams";
let limit = 25;
let order = "rate";
let descending = true;
let sample;

function options(select, entries, fallback) {
  const previous = select.value;
  select.replaceChildren(...entries.map(([value, label]) => new Option(label, value)));
  select.value = entries.some(([value]) => String(value) === previous) ? previous : fallback;
}

function add(counts, kind, count) {
  counts.set(kind, (counts.get(kind) || 0) + count);
}

function collect() {
  const teams = new Map(data.teams.map(([id, name]) => [
    Number(id), {name, games: 0, counts: new Map(), named: 0}
  ]));
  const players = new Map();
  const kinds = new Set();
  let games = 0;
  let unresolved = 0;
  for (const [year, , members, league, penalties, skipped] of data.games) {
    if (year !== Number(season.value) || (scope.value === "league" && !league)) continue;
    games++;
    unresolved += skipped;
    for (const id of members) teams.get(id).games++;
    for (const [id, kind, player, count] of penalties) {
      if (!members.includes(id)) continue;
      const row = teams.get(id);
      kinds.add(kind);
      add(row.counts, kind, count);
      if (!player) continue;
      row.named += count;
      const key = JSON.stringify([id, player.toLowerCase()]);
      if (!players.has(key)) players.set(key, {name: player, id, school: row.name, counts: new Map()});
      add(players.get(key).counts, kind, count);
    }
  }
  return {teams: [...teams].filter(([, row]) => row.games), players: [...players.values()], kinds: [...kinds].sort(), games, unresolved};
}

function count(row, kind) {
  return kind ? row.counts.get(kind) || 0 : [...row.counts.values()].reduce((sum, n) => sum + n, 0);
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
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = label;
      cell.append(button);
      if (key === order) cell.setAttribute("aria-sort", descending ? "descending" : "ascending");
      button.onclick = () => {
        descending = key === order ? !descending : !["name", "rank"].includes(key);
        order = key;
        render();
        const nextHeader = element.tHead.rows[0].cells[cell.cellIndex];
        nextHeader.querySelector("button").focus();
      };
    } else cell.textContent = label;
  }
  const body = element.createTBody();
  for (const [cells, selected] of rows) {
    const row = body.insertRow();
    if (selected) row.className = "selected";
    for (const value of cells) row.insertCell().textContent = value;
  }
  if (!rows.length) {
    const cell = body.insertRow().insertCell();
    cell.colSpan = columns.length;
    cell.textContent = "No named players with this penalty in the selected games.";
  }
}

function render() {
  const {teams, players, kinds, games, unresolved} = sample;
  const selected = Number(team.value);
  const kind = type.value;
  const teamView = view === "teams";
  const own = teams.find(([id]) => id === selected)?.[1];
  const peers = teams.filter(([id]) => id !== selected);
  const peerGames = peers.reduce((sum, [, row]) => sum + row.games, 0);
  const peerRate = penalty => peers.reduce((sum, [, row]) => sum + count(row, penalty), 0) / peerGames;
  const overall = teams.reduce((sum, [, row]) => sum + count(row, kind), 0);
  const named = players.reduce((sum, row) => sum + count(row, kind), 0);
  const dated = Number(season.value) === Math.max(...data.games.map(row => row[0])) ? ` · Through ${data.asOf}` : "";
  get("status").textContent = `${games} covered games${dated} · ${named} of ${overall} selected Big Ten calls name a player · ${unresolved} ambiguous play rows skipped`;
  get("comparison").hidden = false;
  get("mix").hidden = !teamView || !own;
  get("comparison-title").textContent = kind || "All accepted penalties";
  if (teamView) {
    get("benchmark").textContent = own && peerGames ? `Other Big Ten teams average ${fmt(peerRate(kind))} per game` : "";
  } else {
    get("benchmark").textContent = players.length
      ? `${fmt(named / players.length)} per player across ${players.length} Big Ten players with a named penalty` : "";
  }
  const rankings = teamView
    ? teams.map(([id, row]) => ({id, name: row.name, games: row.games, total: count(row, kind), rate: count(row, kind) / row.games}))
    : players.map(row => ({...row, total: count(row, kind), rate: count(row, kind)}));
  for (const row of rankings) {
    row.rank = 1 + rankings.filter(peer => peer.rate > row.rate).length;
  }
  const rows = rankings.filter(row => teamView || (row.total && (!selected || row.id === selected)));
  rows.sort((a, b) => (descending ? -1 : 1) * (order === "name"
    ? a.name.localeCompare(b.name) : a[order] - b[order]) || a.name.localeCompare(b.name));
  const columns = teamView
    ? [["Team","name"], ["Games","games"], ["Calls","total"], ["Per game","rate"], ["Rank","rank"]]
    : [["Player","name"], ["Team"], ["Calls","total"], ["B1G rank","rank"]];
  table("ranking", columns, rows.slice(0, teamView ? rows.length : limit).map(row => [
    teamView ? [row.name, row.games, row.total, fmt(row.rate), row.rank] : [row.name, row.school, row.total, row.rank],
    row.id === selected
  ]), true);
  get("more").hidden = teamView || rows.length <= limit;
  if (teamView && own) {
    get("mix-title").textContent = `${own.name} by penalty type`;
    const mix = kinds.map(penalty => {
      const ownRate = count(own, penalty) / own.games;
      const rank = 1 + peers.filter(([, row]) => count(row, penalty) / row.games > ownRate).length;
      return [[penalty, fmt(ownRate), peerGames ? fmt(peerRate(penalty)) : "—", rank], penalty === kind];
    });
    table("breakdown", [["Penalty"], [own.name], ["B1G peers"], ["Rank"]], mix);
  }
}

function refresh() {
  sample = collect();
  options(type, [["", "All penalties"], ...sample.kinds.map(kind => [kind, kind])], "");
  const schools = sample.teams.map(([id, row]) => [id, row.name]);
  options(team, view === "teams" ? schools : [["", "All teams"], ...schools], view === "teams" ? "120" : "");
  limit = 25;
  render();
}

for (const [name, button] of [["teams", get("teams-view")], ["players", get("players-view")]]) {
  button.onclick = () => {
    if (view === name || !data) return;
    view = name;
    order = "rate";
    descending = true;
    team.value = "";
    for (const value of ["teams", "players"]) get(`${value}-view`).setAttribute("aria-pressed", String(value === view));
    refresh();
  };
}
for (const select of [season, scope]) select.onchange = refresh;
for (const select of [type, team]) select.onchange = () => { limit = 25; render(); };
get("more").onclick = () => { limit += 25; render(); };

fetch("penalties.json").then(response => {
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}).then(result => {
  data = result;
  const years = [...new Set(data.games.map(row => row[0]))].sort((a, b) => b - a);
  options(season, years.map(year => [year, year]), String(years[0]));
  refresh();
}).catch(error => {
  console.error(error);
  get("status").textContent = "Penalty data could not be loaded. Reload the page to try again.";
});
