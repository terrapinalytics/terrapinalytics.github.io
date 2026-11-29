"""Summarize identifiable penalties and enforcement yards from raw ESPN play-by-play."""
from collections import Counter
import re

PENALTY_COLUMNS = "penalty_detail penalty_text penalty_count penalty_team_id yds_penalty".split()
DECLINED = re.compile(r"\bdeclined\b", re.I)
OFFSET = re.compile(r"\b(?:offset(?:ting)?|off-setting)\b", re.I)
MIXED_DECLINE = re.compile(r"\bdeclined\s+(?:-?\d+ yards?\b|.{0,100}\benforced\b)", re.I)
ENFORCED = re.compile(r"\benforced\b|\bto the\b|\b\d+ yards?\b", re.I)
NAME = re.compile(r"[\w.'’\-]+(?:[, ]+[\w.'’\-]+)*$")
PLAYER = re.compile(r"\((?:#\d+\s+)?([^()]+)\)")
TYPES = {
    "Offensive Holding": "Holding", "Defensive Holding": "Holding",
    "Defensive Pass Interference": "Pass Interference", "Offensive Pass Interference": "Pass Interference",
    "Defensive Offside": "Offside", "Offensive Offside": "Offside",
}


def named_player(text):
    for match in PLAYER.finditer(re.split(r"\b(?:enforced|declined)\b", text, maxsplit=1, flags=re.I)[0]):
        name = match[1].strip()
        if not NAME.fullmatch(name) or not name[0].isalpha() or not re.search(r"[., ]", name) or re.search(
            r"\b(?:yards?|play|down|team|penalty|replay|half|goal)\b|\d", name, re.I
        ):
            continue
        if "," in name:
            last, first = name.split(",", 1)
            name = f"{first.strip()} {last.strip()}"
        return name
    on_player = re.search(r"\bon ([A-Z][A-Z'’.-]+), ([\w'’.-]+(?: [IV]+)?)\s+enforced\b", text)
    if on_player:
        return f"{on_player[2]} {on_player[1].title()}"
    return None


def summarize(records):
    sides = {records[0]["homeTeamId"], records[0]["awayTeamId"]}
    counts = Counter()
    yards = Counter()
    unknown_yards = Counter()
    unresolved = 0
    for play in records:
        if not play.get("penalty_count"):
            continue
        text = play["penalty_text"] or ""
        # The upstream count can include incidental mentions such as "nullified by penalty".
        clauses = re.split(r"\bPENALTY\b\s*(?!,)", text, flags=re.I)
        if play["penalty_offset"] or OFFSET.search(text):
            continue
        declined = bool(play["penalty_all_declined"] or play["penalty_enforcement"] == "declined" or DECLINED.search(text))
        team = play["penalty_team_id"]
        if team not in sides or MIXED_DECLINE.search(text) or sum(bool(p.strip()) for p in clauses[1:]) > 1 or (
            len(clauses) > 1 and (ENFORCED.search(clauses[0]) or re.search(r"\bpenalty,", text, re.I))
        ):
            unresolved += 1
            continue
        if not (declined or ENFORCED.search(text) or play["yds_penalty"] or
                play["penalty_enforcement"] in {"no_play", "negating_foul", "play_stands"}):
            unresolved += 1
            continue
        kind = play["penalty_detail"]
        kind = TYPES.get(kind, kind) if kind and kind not in {"Missing", "Declined"} else "Unclassified"
        name = named_player(clauses[-1])
        key = (team, kind, name, declined)
        counts[key] += 1
        if not declined:
            try:
                yards[key] += abs(int(play["yds_penalty"]))
            except (TypeError, ValueError):
                unknown_yards[key] += 1
    return [[*key, count, yards[key], unknown_yards[key]] for key, count in counts.items()], unresolved


def append_penalty_game(output, year, records, members, league_game):
    head = records[0]
    teams = [team for team in (head["homeTeamId"], head["awayTeamId"]) if team in members]
    if not teams or str(head["id"]).startswith("cfbd:"):
        return
    counts, unresolved = summarize(records)
    output.append([year, str(head["game_id"]), teams, league_game, counts, unresolved])
