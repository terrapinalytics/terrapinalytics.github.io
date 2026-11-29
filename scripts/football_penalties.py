"""Summarize identifiable penalties and enforcement yards from raw ESPN play-by-play."""
from collections import Counter
import re

PENALTY_COLUMNS = """
penalty_detail penalty_text penalty_count penalty_team_id yds_penalty
kickoff_play punt_play field_goal_result
""".split()
DECLINED = re.compile(r"\bdeclined\b", re.I)
OFFSET = re.compile(r"\b(?:offset(?:ting)?|off-setting)\b", re.I)
MIXED_DECLINE = re.compile(r"\bdeclined\s+(?:-?\d+ yards?\b|.{0,100}\benforced\b)", re.I)
ENFORCED = re.compile(r"\benforced\b|\bto the\b|\b\d+ yards?\b", re.I)
KICK_TYPES = re.compile(r"kickoff|\bpunt\b|field goal|extra point", re.I)
KICK_PLAY = re.compile(r"\b(?:punts?\s+\d+|punt attempt|kickoff|field[ -]goal attempt|extra[ -]point|kick attempt)\b", re.I)
KICK_FOULS = {"Kick Catch Interference", "Roughing the Kicker", "Running Into Kicker", "Roughing the Holder",
              "Illegal Contact With Snapper"}
SCRIMMAGE_FOULS = {"Intentional Grounding", "Ineligible Downfield", "Pass Interference", "Roughing the Passer",
                    "Illegal Forward Pass", "Illegal Touch-Pass"}
SCRIMMAGE_ACTION = re.compile(r"\b(?:rush(?:es|ed)?|runs?)\s+(?:up|left|right|middle|for|to)|"
                              r"\b(?:pass(?:es)? (?:complete|incomplete)|sacked|two[ -]point)\b", re.I)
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


DEAD_BALL_TYPES = {"False Start", "Delay of Game", "Illegal Snap", "Encroachment", "Disconcerting Signals"}
NO_PLAY = re.compile(r"\bno play\b", re.I)

TYPE_ALIASES = {
    "Ineligible Downfield": ("ineligiblereceiverdownfield", "ineligibledownfield"),
    "Illegal Use of Hands": ("illegaluseofthehands", "illegaluseofhands"),
    "Assisting the Runner": ("assistingtherunner", "helpingtherunner"),
    "Illegal Block": ("illegalblockinback",),
    "False Start": ("falsestart",),
    "Roughing the Passer": ("roughingthepasser",),
    "Delay of Game": ("delayofgame",),
    "Unsportsmanlike Conduct": ("unsportsmanlikeconduct",),
    "Face Mask": ("facemask",),
    "Illegal Contact With Snapper": ("illegalcontactwithsnapper",),
    "Illegal Contact": ("illegalcontact",),
    "Equipment Violation": ("equipmentviolation",),
    "Return From Out of Bounds": ("returnfromoutofbounds",),
}


def penalty_type(detail, clause):
    if detail and detail not in {"Missing", "Declined"}:
        return TYPES.get(detail, detail)
    # Read only the foul clause, allowing for ESPN's run-together labels.
    description = re.split(r"[(]|\bon\s|\benforced\b|\bdeclined\b|\s-?\d+\s+yards?\b", clause, maxsplit=1, flags=re.I)[0]
    compact = re.sub(r"[^a-z]", "", description.lower())
    return next((label for label, aliases in TYPE_ALIASES.items() if compact.endswith(aliases)), "Unclassified")


def play_context(play):
    description = play["text"] or ""
    # A merged scoring row can describe a try after the flag. Read the action before it.
    action = re.split(r"\bpenalty\b", description, maxsplit=1, flags=re.I)[0]
    if (play["kickoff_play"] or play["punt_play"] or KICK_TYPES.search(play["type.text"] or "")
            or (not play["scrimmage_play"] and (play["field_goal_result"] or KICK_PLAY.search(action)))):
        return "S"
    if play["scrimmage_play"] or SCRIMMAGE_ACTION.search(action):
        return "scrimmage"
    return None


def replay_context(play, kind, following):
    if (play["down"] not in (0, 4) or not play["drive.id"] or play["penalty_all_declined"]
            or DECLINED.search(play["penalty_text"] or "")
            or not (play["penalty_no_play"] or kind in DEAD_BALL_TYPES or NO_PLAY.search(play["text"] or ""))):
        return None
    for next_play in following:
        if (next_play["period"] != play["period"] or next_play["drive.id"] != play["drive.id"]
                or next_play["pos_team_id"] != play["pos_team_id"]):
            break
        raw_type = next_play["type.text"]
        if raw_type == "Timeout":
            continue
        if next_play["down"] != play["down"]:
            break
        context = play_context(next_play)
        if context or raw_type != "Penalty" or next_play["penalty_all_declined"]:
            return context
    return None


def penalty_unit(play, team, sides, kind, following=()):
    context = play_context(play)
    if context == "S" or kind in KICK_FOULS:
        return "S"
    possession = play["pos_team_id"]
    if possession not in sides:
        return "U"
    if context == "scrimmage" or kind in SCRIMMAGE_FOULS or play["down"] in (1, 2, 3):
        return "O" if team == possession else "D"
    replay = replay_context(play, kind, following)
    if replay == "S":
        return "S"
    if replay == "scrimmage":
        return "O" if team == possession else "D"
    return "U"


def summarize(records):
    sides = {records[0]["homeTeamId"], records[0]["awayTeamId"]}
    counts = Counter()
    yards = Counter()
    unknown_yards = Counter()
    unresolved = 0
    plays = sorted(records, key=lambda play: play["game_play_number"])
    for index, play in enumerate(plays):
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
        clause = clauses[-1]
        kind = penalty_type(play["penalty_detail"], clause)
        name = named_player(clause)
        unit = penalty_unit(play, team, sides, kind, plays[index + 1:index + 5])
        key = (team, kind, name, declined, unit)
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
