"""Build season-to-date D-I profiles from paired hoopR team box scores."""
import csv
import hashlib
from importlib import import_module
import json
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen
from zoneinfo import ZoneInfo

today = datetime.now(ZoneInfo("America/New_York")).date()
season = today.year + (today.month >= 10)
release = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download"
espn = "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball"
teams_url = f"{espn}/teams?groups=50&limit=1000"
fields = "field_goals_made field_goals_attempted three_point_field_goals_made three_point_field_goals_attempted total_turnovers offensive_rebounds defensive_rebounds steals free_throws_made free_throws_attempted assists blocks fouls".split()


def rates(a, b):
    fg, fga, three, attempts, to, orb, drb, _, ft, fta = [a[k] for k in fields[:10]]
    possessions = fga - orb + to + .475 * fta
    def pct(n, d):
        return 100 * n / d if d else None
    return [pct(fg + .5 * three, fga), pct(fg-three, fga-attempts),
            pct(three, attempts), pct(attempts, fga), pct(to, possessions),
            pct(b["steals"], possessions), pct(to-b["steals"], possessions),
            pct(orb, orb+b["defensive_rebounds"]), pct(drb, drb+b["offensive_rebounds"]),
            pct(fta, fga), pct(ft, fta), pct(a["assists"], fg), pct(b["blocks"], fga-attempts), pct(b["fouls"], possessions)]


def build(teams, rows, players, bios):
    ids = {t["team"]["id"] for t in teams["sports"][0]["leagues"][0]["teams"]}
    games = defaultdict(dict)
    for row in rows:
        if row["team_id"] in ids and row["opponent_team_id"] in ids and row["season_type"] in ("2", "3"):
            games[row["game_id"]][row["team_id"]] = row
    totals = defaultdict(lambda: [Counter(), Counter()])
    included = set()
    dates = []
    for sides in games.values():
        if len(sides) != 2:
            continue
        a, b = sides.values()
        try:
            stats = [Counter({k: int(s[k]) for k in fields}) for s in (a, b)]
        except ValueError:
            continue
        for i, team in enumerate((a, b)):
            own, opp = totals[team["team_id"]]
            own.update(stats[i])
            opp.update(stats[1-i])
        included.add(a["game_id"])
        dates.append(a["game_date"])
    profiles = {t: [rates(a,b), rates(b,a)] for t,(a,b) in totals.items()}
    for side in range(2):
        for i in range(14):
            low = (i in (4,5,6,12)) != bool(side)
            values = {t: round(p[side][i], 8) for t,p in profiles.items() if p[side][i] is not None}
            ordered = sorted(values.values(), reverse=not low)
            ranks = {v: r for r,v in reversed(list(enumerate(ordered, 1)))}
            for t,v in values.items():
                profiles[t][side][i] = [round(v,1), ranks[v]]
    if len(profiles) < 2:
        raise ValueError("Insufficient Division I box scores")
    minutes = defaultdict(Counter)
    game_minutes = defaultdict(float)
    for row in players:
        if row["game_id"] in included and row["minutes"]:
            n = float(row["minutes"])
            if n > 0:
                minutes[row["team_id"]][row["athlete_id"]] += n
                game_minutes[row["game_id"]] += n
    bio = {r["athlete_id"]: r for r in bios}
    duration = Counter()
    for game in included:
        # Ten players on court. Round the combined box minutes to the nearest OT.
        length = max(40, round(game_minutes[game] / 50) * 5)
        for team in games[game]:
            duration[team] += length
    comparison = {}
    def possessions(s):
        return s["field_goals_attempted"] - s["offensive_rebounds"] + s["total_turnovers"] + .475*s["free_throws_attempted"]
    for team, (own, opp) in totals.items():
        tempo = 20*(possessions(own)+possessions(opp))/duration[team]
        heights, experience = [], []
        rotation = [(pid,m) for pid,m in minutes[team].items() if m >= .1*duration[team]]
        for pid, m in rotation:
            row = bio.get(pid,{})
            if row.get("height"):
                heights.append((float(row["height"]), m))
            if row.get("experience_years") and int(row["experience_years"]) >= 1:
                experience.append((int(row["experience_years"])-1, m))
        frontcourt = .4 * sum(m for _,m in heights)
        remaining, weighted = frontcourt, 0
        for h,m in sorted(heights, reverse=True):
            used = min(remaining,m)
            weighted += h*used
            remaining -= used
        height = weighted/frontcourt if frontcourt and len(heights)==len(rotation) else None
        years = (sum(y*m for y,m in experience)/sum(m for _,m in experience)
                 if experience and len(experience)==len(rotation) else None)
        comparison[team] = [tempo,height,years]
    for i in range(3):
        values = sorted((p[i] for p in comparison.values() if p[i] is not None),reverse=True)
        for row in comparison.values():
            if row[i] is not None:
                row[i] = [round(row[i],2),values.index(row[i])+1]
    return {"through":max(dates), "teams":profiles, "comparison":comparison}


def read_source(url, manifest, timeout=90):
    with urlopen(url, timeout=timeout) as response:
        raw = response.read()
    manifest.append({'url': url, 'sha256': hashlib.sha256(raw).hexdigest()})
    return raw


def season_rows(tag, file, manifest):
    url = f"{release}/espn_mens_college_basketball_{tag}/{file}_{season}.csv"
    return csv.DictReader(read_source(url, manifest).decode().splitlines())


def cbbd_matchups(key, profile_ids):
    cbbd = import_module('check-cbbd')
    ratings = cbbd.get_rows('/ratings/adjusted', season, key)
    stats = cbbd.get_rows('/stats/team/season', season, key)
    teams = cbbd.get_rows('/teams', season, key)
    _, _, values, covered, maryland = cbbd.validate(ratings, stats, season)
    crosswalk = {row['id']: row['sourceId'] for row in teams
                 if row['id'] in values and row['sourceId'] in profile_ids}
    if (crosswalk.get(maryland) != '120' or len(set(crosswalk.values())) != len(crosswalk)
            or len(crosswalk) < .95 * len(profile_ids)):
        raise ValueError('CBBD crosswalk did not reconcile to ESPN Division I teams')

    sources = [{
        'url': f'{cbbd.BASE_URL}{endpoint}?season={season}',
        'sha256': hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest(),
        'hashBasis': 'canonical JSON',
    } for endpoint, rows in (('/ratings/adjusted', ratings), ('/stats/team/season', stats), ('/teams', teams))]
    schedule = json.loads(read_source(f'{espn}/teams/120/schedule?season={season}&seasontype=2', sources, 40))
    ids = {side['team']['id'] for event in schedule['events']
           for side in event['competitions'][0]['competitors']} & profile_ids
    if '120' not in ids or len(ids) < 10:
        raise ValueError('Insufficient Maryland schedule coverage for CBBD ratings')
    adjusted = {}
    for team_id, espn_id in crosswalk.items():
        if espn_id not in ids or team_id not in covered:
            continue
        offense, defense, net, offense_rank, defense_rank, net_rank = values[team_id]
        adjusted[espn_id] = [[round(offense, 1), offense_rank], [round(defense, 1), defense_rank],
                             [round(net, 1), net_rank], net_rank]
    if '120' not in adjusted or len(adjusted) < .95 * len(ids):
        raise ValueError('Insufficient CBBD rating coverage for Maryland and its opponents')
    return {'adjusted': adjusted, 'ratingsCount': len(values), 'retrievedAt': utc_now(),
            'expectedMatchupTeams': len(ids), 'sources': sources}


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


if __name__ == "__main__":
    sources = []
    teams = json.loads(read_source(teams_url, sources, 40))
    data = build(teams, season_rows("team_boxscores", "team_box", sources),
                 season_rows("player_boxscores", "player_box", sources),
                 season_rows("player_core", "player_core", sources))
    data['provenance'] = {'retrievedAt': utc_now(), 'expectedTeams': len(teams['sports'][0]['leagues'][0]['teams']),
                          'sources': sources}
    ratings = json.loads(Path(__file__).with_name("torvik-ratings.json").read_text())
    if ratings["season"] == season:
        data.update({key: ratings[key] for key in ("ratingsDate", "ratingsCount", "adjusted")})
        data["ratingsDateBasis"] = "retrieved"
    if key := os.environ.get('CBBD_API_KEY'):
        try:
            data['cbbd'] = cbbd_matchups(key, set(data['teams']))
        except (SystemExit, URLError, TimeoutError, ValueError, KeyError, TypeError) as error:
            print(f'CBBD matchup ratings unavailable. Using the saved Torvik snapshot. {error}', file=sys.stderr)
            if summary := os.environ.get('GITHUB_STEP_SUMMARY'):
                with Path(summary).open('a') as stream:
                    stream.write('CBBD matchup ratings unavailable. Pages used the saved Torvik snapshot.\n')
    Path("assets/basketball-live/profiles.json").write_text(json.dumps(data, separators=(",",":")))
