"""Render project coverage notes from the data shipped with the site."""

import base64
import csv
from datetime import date
import gzip
from html import escape
import json
import os
from pathlib import Path
import re


ASSETS = Path("assets")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_packed(path):
    return json.loads(gzip.decompress(base64.b64decode(path.read_bytes())))


def read_js_data(path):
    payload = path.read_text(encoding="utf-8").partition("=")[2]
    return json.loads(payload.strip().removesuffix(";"))


def csv_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def datestr(value):
    day = date.fromisoformat(value)
    return f"{day:%B} {day.day}, {day.year}"


def season_label(first_year):
    return f"{first_year}–{(first_year + 1) % 100:02}"


def span(values, label=str):
    first, last = min(values), max(values)
    return label(first) if first == last else f"{label(first)} to {label(last)}"


def build_notes():
    football = read_json(ASSETS / "football-success/coverage.json")
    football_seasons = football["seasons"]
    football_latest = datestr(football["asOf"])
    penalties = f"Big Ten games through {football_latest}."
    power = football["bySeason"][-1].get("powerPenaltiesThrough")
    if power:
        labels = [("ACC", "ACC"), ("Big12", "Big 12"), ("SEC", "SEC")]
        if all(power[key]["box"] == power[key]["playByPlay"] == football["asOf"] for key, _ in labels):
            penalties = f"Big Ten, ACC, Big 12 and SEC games through {football_latest}."
        else:
            for key, label in labels:
                box, pbp = power[key]["box"], power[key]["playByPlay"]
                if box and box == pbp:
                    penalties += f" {label} games through {datestr(box)}."
                elif box and pbp:
                    penalties += f" {label} box scores through {datestr(box)} and play-by-play through {datestr(pbp)}."
                elif box:
                    penalties += f" {label} box scores through {datestr(box)}."
    else:
        penalties += f" ACC, Big 12 and SEC coverage includes the {football_seasons[-1]} season."

    fouls = read_json(ASSETS / "fouls/meta.json")
    foul_ranges = [row["year"] - 1 for row in fouls["seasons"] if row["games"]]

    finance = read_packed(ASSETS / "finance/data.packed.txt")["records"]
    finance_periods = {
        source: span([r["y"] for r in finance if r["a"] == source and r["status"] == "available"],
                     lambda year: f"FY{year}")
        for source in ("NCAA", "EADA")
    }
    spending = csv_rows(ASSETS / "finance/escalation/annual_series.csv")
    headline_years = [int(r["year"]) for r in spending
                      if r["series"] == "Total athletics expense" and r["index"]]

    recruiting = read_js_data(ASSETS / "recruiting/data.js")
    classes = [row[0] for row in recruiting["players"]]
    titles = read_packed(ASSETS / "championships/data.packed.txt")["records"]
    title_years = [int(row["y"][:4]) for row in titles]

    fees = ASSETS / "articles/student-fee-dashboard"
    current_years = [int(row["fee_schedule_period"][:4])
                     for row in read_js_data(fees / "data.js")
                     if re.fullmatch(r"\d{4}[-–]\d{2}", row["fee_schedule_period"])]
    fee_history = re.findall(r'<tr\b[^>]*\bdata-school="[^"]+"[^>]*>\s*<td>[^<]+</td>\s*<td>(\d{4})[–-]\d{2}</td>',
                             (fees / "history.html").read_text(encoding="utf-8"))

    cbb_rankings = read_packed(ASSETS / "cbb-rankings/data.packed.txt")
    return {
        "athletics-spending-index": f"Headline spending index covers {span(headline_years, lambda year: f'FY{year}')}. Coverage varies by series.",
        "championships": f"Recorded championships span {span(title_years, season_label)}. The latest season is in progress.",
        "coaching": f"Archived coaching odds as of {datestr(read_json(ASSETS / 'coaching/odds.json')['as_of'])}.",
        "finance": f"NCAA/Knight-Newhouse reporting covers {finance_periods['NCAA']}. EADA reporting covers {finance_periods['EADA']}.",
        "football-officiating": penalties,
        "football-success": f"Play-by-play covers the {span(football_seasons)} seasons, with games through {football_latest}.",
        "officiating": (
            f"Game coverage spans {span(foul_ranges, season_label)}. "
            f"Box scores through {datestr(fouls['through'])}, named referee crews through {datestr(fouls['crewThrough'])}, "
            f"reconciled foul types through {datestr(fouls['typesThrough'])}, and "
            f"tracked player possessions through {datestr(fouls['playersThrough'])}."
        ),
        "cbb-program-rankings": f"Ranking research as of {datestr(cbb_rankings['asOf'])}. Completed seasons through {season_label(cbb_rankings['seasonEnd'] - 1)}; metric coverage varies.",
        "program-rankings": f"Ranking benchmark as of {datestr(read_json(ASSETS / 'coaching/rankings.json')['as_of'])}. Underlying data spans multiple years.",
        "recruiting": f"Recruiting classes {span(classes)}. Data snapshot dated {datestr(recruiting['snapshot'])}.",
        "student-costs-current": f"Latest published fee schedules are for {season_label(max(current_years))}. Some schools use earlier prices or estimates.",
        "student-costs-history": f"Recorded fee history spans {span([int(year) for year in fee_history], season_label)}. Coverage varies by school.",
    }


def stamp_notes(site):
    for slug, note in build_notes().items():
        page = "student-athletics-costs" if slug.startswith("student-costs-") else slug
        path = site / "projects" / f"{page}.html"
        if not path.is_file():
            continue  # Quarto can also render one project page at a time.
        original = path.read_text(encoding="utf-8")
        marker = f'<p class="data-coverage" id="coverage-{slug}">'
        pattern = re.escape(marker) + r"[^<]*</p>"
        updated, count = re.subn(pattern, lambda _: f"{marker}{escape(note)}</p>", original)
        if count != 1:
            raise ValueError(f"{path}: expected one coverage note for {slug}")
        if updated != original:
            path.write_text(updated, encoding="utf-8")


def include_analytics(site):
    tag = '<script type="module" src="/assets/analytics.mjs?v=2"></script>'
    pages = list(site.glob("*.html"))
    for directory in ("assets", "projects", "articles"):
        pages.extend((site / directory).rglob("*.html"))
    for page in pages:
        original = page.read_text(encoding="utf-8")
        if tag in original:
            continue
        updated = re.sub(r"</head>", lambda m: tag + "\n" + m[0], original, count=1, flags=re.IGNORECASE)
        if updated != original:
            page.write_text(updated, encoding="utf-8")


if __name__ == "__main__":
    from importlib import import_module

    site = Path(os.environ.get("QUARTO_PROJECT_OUTPUT_DIR", "_site"))
    stamp_notes(site)
    import_module("cbb_records").build(site)
    import_module("build-spending-coverage").build(site)
    include_analytics(site)
    import_module("experience").build(site)
