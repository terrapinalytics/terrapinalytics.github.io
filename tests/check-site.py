"""Check published dashboard pages and the preset views linked from articles."""

from html.parser import HTMLParser
import json
from pathlib import Path
import sys
from urllib.parse import parse_qs, unquote, urlsplit


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.links = []
        self.main_links = []
        self.in_main = False
        self.frames = []
        self.scripts = []
        self.stylesheets = []
        self.images = []
        self.ids = set()
        self.coverage = {}
        self.coverage_key = None
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        if tag == "p" and attrs.get("class") == "data-coverage":
            self.coverage_key = attrs.get("id")
        if tag == "main":
            self.in_main = True
        if tag == "a" and "href" in attrs:
            if self.in_main:
                self.main_links.append(attrs["href"])
            self.links.append(attrs["href"])
        if tag == "link" and attrs.get("rel") == "stylesheet" and "href" in attrs:
            self.stylesheets.append(attrs["href"])
        if tag == "img" and "src" in attrs:
            self.images.append(attrs["src"])
        if tag in {"iframe", "script"} and "src" in attrs:
            (self.frames if tag == "iframe" else self.scripts).append(attrs["src"])

    def handle_data(self, data):
        if self.coverage_key:
            self.coverage[self.coverage_key] = self.coverage.get(self.coverage_key, "") + data

    def handle_endtag(self, tag):
        if tag == "p":
            self.coverage_key = None
        if tag == "main":
            self.in_main = False


def local_file(site, page, url):
    path = urlsplit(url)
    if path.scheme or path.netloc or not path.path:
        return None
    name = unquote(path.path)
    target = site / name.lstrip("/") if name.startswith("/") else page.parent / name
    if target.is_dir():
        target /= "index.html"
    return target


def preset_link(page, *, path_end, field=None):
    matches = [
        urlsplit(link) for link in page.links
        if urlsplit(link).path.endswith(path_end)
        and (field is None or field in parse_qs(urlsplit(link).query))
    ]
    assert len(matches) == 1, f"Expected one preset link to {path_end}"
    return matches[0]


def main(site):
    pages = [site / "index.html"]
    pages += list((site / "articles").glob("*.html"))
    pages += list((site / "projects").glob("*.html"))
    dashboards = []
    for path in pages:
        page = Page(path)
        for url in page.links + page.frames + page.scripts:
            target = local_file(site, path, url)
            assert target is None or target.is_file(), f"{path}: missing {url}"
        if path.parent.name == "projects" and path.name != "index.html":
            coverage = ("student-costs-current", "student-costs-history") if path.stem == "student-athletics-costs" else (path.stem,)
            for slug in coverage:
                key = f"coverage-{slug}"
                assert page.coverage.get(key, "").strip(), f"{path}: missing coverage note for {slug}"
        if path == site / "projects" / "student-athletics-costs.html":
            targets = [local_file(site, path, url).resolve() for url in page.frames]
            dashboard_dir = site / "assets" / "articles" / "student-fee-dashboard"
            assert targets == [(dashboard_dir / name).resolve() for name in ("index.html", "history.html")], (
                f"{path}: expected current and historical dashboard embeds"
            )
            standalone_links = {local_file(site, path, url).resolve() for url in page.links
                                if local_file(site, path, url) is not None}
            assert set(targets) <= standalone_links, f"{path}: missing standalone dashboard link"
            explore = site / "projects" / "index.html"
            assert any(target is not None and target.resolve() == path.resolve()
                       for url in Page(explore).links if (target := local_file(site, explore, url))), (
                f"{path}: missing Explore link"
            )
        elif path.parent.name == "projects" and path.name != "index.html":
            if path.name == "maryland-basketball-live.html":
                assert not page.frames and "scoreboard" in page.ids, f"{path}: expected inline dashboard"
            else:
                assert len(page.frames) == 1, f"{path}: expected one dashboard embed"
                assert page.frames[0] in page.links, f"{path}: missing full-screen link"
            embeds = [local_file(site, path, url) for url in page.frames] or [path]
            for embed in embeds:
                styles = Page(embed).stylesheets
                shared = [url for url in styles if urlsplit(url).path.endswith("/dashboard-controls.css")]
                assert len(shared) == 1, f"{embed}: expected shared dashboard controls stylesheet"
                assert local_file(site, embed, shared[0]).is_file(), f"{embed}: missing {shared[0]}"
            dashboards.append(path.name)
    assert len(dashboards) >= 8, f"Missing dashboard pages: found {dashboards}"

    home = Page(site / "index.html")
    home_dashboard_links = {local_file(site, site / "index.html", url) for url in home.links}
    home_images = {local_file(site, site / "index.html", url) for url in home.images}
    for name in dashboards:
        assert site / "projects" / name in home_dashboard_links, f"Homepage missing direct link to {name}"
        if name == "maryland-basketball-live.html":
            explore = site / "projects" / "index.html"
            assert any(target is not None and target.resolve() == (site / "projects" / name).resolve()
                       for url in Page(explore).links if (target := local_file(site, explore, url))), (
                f"{name}: missing Explore link"
            )
            for asset in ("app.mjs", "metrics.mjs", "score-trend.mjs", "half-box.mjs", "style.css"):
                assert (site / "assets" / "basketball-live" / asset).is_file(), f"Missing dashboard asset {asset}"
            continue  # Listed in Explore on the homepage, outside the preview carousel.
        if name == "football-officiating.html":
            football = site / "assets" / "football-success"
            for asset in ("penalties.html", "penalties.js", "season-range.js", "coverage.json"):
                assert (football / asset).is_file(), f"Missing dashboard asset {asset}"
            coverage = json.loads((football / "coverage.json").read_text())
            seasons = coverage.get("seasons", [])
            assert seasons and seasons == list(range(2004 if coverage.get("historyRevision",0) >= 4 else 2014, seasons[-1] + 1)), "Football history snapshot is incomplete"
            for year in seasons:
                folder = football / "seasons" / str(year)
                for asset in ("penalties.json", "benchmark.json.gz", *(f"teams/{team}.json" for team, _ in coverage["teams"])):
                    assert (folder / asset).is_file(), f"Missing {year} dashboard asset {asset}"
            continue  # Linked under Football in the Explore menu.
        preview = site / "assets" / "home" / Path(name).with_suffix(".webp")
        assert preview in home_images and preview.is_file(), f"Missing homepage screenshot for {name}"
    assert not any((urlsplit(link).hostname or "").endswith(".chatgpt.site") for link in home.links), (
        "Homepage dashboard links should go to the GitHub Pages project pages"
    )

    explore = site / "projects" / "index.html"
    directory = Page(explore)
    catalog = {target.resolve() for url in directory.main_links if (target := local_file(site, explore, url))}
    for project in explore.parent.glob("*.html"):
        if project != explore:
            assert project.resolve() in catalog, f"Explore is missing {project.name}"
            assert project in home_dashboard_links, f"Navigation is missing {project.name}"
    for category in ("football", "basketball", "college-athletics"):
        assert category in directory.ids
        assert any(urlsplit(url).fragment == category and local_file(site, site / "index.html", url) == explore
                   for url in home.main_links), f"Missing homepage category {category}"

    for project, article in [
        ("recruiting", "recruiting-distance"),
        ("athletics-spending-index", "college-athletics-spending-index"),
        ("student-athletics-costs", "mandatory-athletics-fees"),
        ("finance", "mandatory-athletics-fees"),
        ("finance", "college-athletics-spending-index"),
    ]:
        dashboard = site / "projects" / (project + ".html")
        companion = site / "articles" / (article + ".html")
        for source, target in ((dashboard, companion), (companion, dashboard)):
            assert any(link.resolve() == target.resolve() for url in Page(source).main_links
                       if (link := local_file(site, source, url))), (
                f"{source.name}: missing companion link to {target.name}"
            )

    recruiting = preset_link(Page(site / "articles/recruiting-distance.html"), path_end="dashboard.html")
    mapped = parse_qs(recruiting.fragment)
    assert {key: mapped[key] for key in ("t", "a", "b", "s", "r")} == {
        "t": ["blue"], "a": ["2010"], "b": ["2025"], "s": ["Maryland"], "r": ["250"]
    }

    spending_page = site / "articles/college-athletics-spending-index.html"
    spending = preset_link(Page(spending_page), path_end="athletics-spending-index.html", field="chart")
    chart = parse_qs(parse_qs(spending.query)["chart"][0])
    assert spending.fragment in Page(local_file(site, spending_page, spending.geturl())).ids
    assert chart["base"] == chart["first"] == ["2019"] and chart["last"] == ["2025"]
    assert chart["series"] == [
        "Total athletics spending benchmark",
        "Total athletics expense|Same 53 reporting Power Four|EADA",
        "CPI-U comparator",
    ]
    print(f"Checked local links, {len(dashboards)} dashboard pages, homepage dashboard links, and two article presets.")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
