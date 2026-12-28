"""Bounded HTML/Markdown acquisition. No Firecrawl Cloud; Bright Data off by default."""
import argparse
import asyncio
import datetime as dt
import hashlib
from html.parser import HTMLParser
import json
import os
import pathlib
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

LIMIT = 2_000_000
RESERVE = 1000
# Explicit public, non-shopping sources only. Add reviewed sources here.
SOURCES = {
    "example": ("https://example.com/", ("Example Domain",)),
    "cpi-overview": ("https://www.bls.gov/cpi/", ("Consumer Price Index",)),
}

class Unavailable(Exception):
    pass

class Refused(Unavailable):
    pass

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise Refused("redirect requires source review")

class ExtractText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hidden = 0
        self.parts = []
    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.hidden += 1
    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self.hidden:
            self.hidden -= 1
    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)

@dataclass(frozen=True)
class Result:
    provider: str
    text: str

def validate(text, markers):
    if not isinstance(text, str) or len(text.encode()) > LIMIT:
        raise Unavailable("invalid response size")
    compact = " ".join(text.split())
    if any(x in compact.casefold() for x in ("verify you are human", "access denied", "captcha challenge", "too many requests")):
        raise Refused("access restriction")
    if not compact or any(m.casefold() not in compact.casefold() for m in markers):
        raise Unavailable("source marker missing")
    return compact

def direct(url):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open(urllib.request.Request(url, headers={
            "User-Agent": "Terrapinalytics public research source check",
            "Accept": "text/html"}), timeout=20) as response:
            if response.headers.get_content_type() != "text/html":
                raise Unavailable("not HTML")
            body = response.read(LIMIT + 1)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 429, 451):
            raise Refused("source restricted or rate limited") from None
        raise Unavailable("HTTP failure") from None
    except OSError:
        raise Unavailable("network failure") from None
    if len(body) > LIMIT:
        raise Unavailable("response too large")
    parser = ExtractText()
    parser.feed(body.decode("utf-8", errors="replace"))
    return " ".join(parser.parts)

def local(url):
    # Do not inherit provider keys, proxy variables, or stored credentials.
    with tempfile.TemporaryDirectory() as home:
        env = {k: os.environ[k] for k in ("PATH", "LANG", "LC_ALL", "SYSTEMROOT") if k in os.environ}
        env.update(HOME=home, FIRECRAWL_LOCAL_HOME=home, FIRECRAWL_CLOUD="off",
                   FIRECRAWL_LOCAL_BROWSER="never", FIRECRAWL_CLI_CREDENTIALS=home+"/no-key")
        try:
            proc = subprocess.run(
                ["firecrawl-local", "scrape", url, "--public-only", "--browser", "never", "--timeout", "20000"],
                env=env, capture_output=True, timeout=35, check=False)
            if len(proc.stdout) > LIMIT:
                raise Unavailable("local output too large")
            obj = json.loads(proc.stdout)
        except (OSError, subprocess.TimeoutExpired, ValueError):
            raise Unavailable("local scrape failed") from None
        if not isinstance(obj, dict):
            raise Unavailable("unexpected local response")
        data = obj.get("data", obj)
        if not isinstance(data, dict):
            raise Unavailable("unexpected local result")
        metadata = data.get("metadata") or {}
        if (data.get("blocked") or obj.get("blocked") or obj.get("code") == "BLOCKED_TARGET"
                or metadata.get("statusCode") in (401, 403, 429, 451)):
            raise Refused("local source restricted")
        if "firecrawl-cloud" in (obj.get("source"), data.get("source")):
            raise Refused("unexpected cloud result")
        if proc.returncode or obj.get("success") is False:
            raise Unavailable("local scrape unsuccessful")
        return data.get("markdown")

def bright_allowed(remaining, observed_at, now, approved):
    """A single manual fetch only, never a recurring account-wide budget claim."""
    if not approved or not isinstance(remaining, int) or not RESERVE < remaining <= 5000:
        return False
    if observed_at is None or observed_at.tzinfo is None:
        return False
    observed_at = observed_at.astimezone(dt.timezone.utc)
    age = now - observed_at
    return 0 <= age.total_seconds() <= 900 and observed_at.strftime("%Y-%m") == now.strftime("%Y-%m")

async def _bright(url, token):
    # Optional dependency, only for manually approved requests. No browser/record tools.
    from mcp import ClientSession
    from mcp.client.streamable_http import streamablehttp_client
    endpoint = "https://mcp.brightdata.com/mcp?" + urllib.parse.urlencode({"token":token})
    async with streamablehttp_client(endpoint) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool("web_fetch", {"url":url})
            if result.isError:
                raise Unavailable("Bright Data returned an error")
            return "\n".join(c.text for c in result.content if c.type == "text")

def bright(url, remaining, observed_at, approved):
    now = dt.datetime.now(dt.timezone.utc)
    if not bright_allowed(remaining, observed_at, now, approved):
        raise Unavailable("Bright Data disabled or fresh verified headroom missing")
    token = os.environ.get("BRIGHT_DATA_API_TOKEN")
    if not token:
        raise Unavailable("Bright Data token missing")
    try:
        return asyncio.run(asyncio.wait_for(_bright(url, token), timeout=45))
    except Exception:
        # Never emit exceptions from SDK requests: they may contain URL credentials.
        raise Unavailable("Bright Data request failed; do not retry before usage review") from None

def acquire(source, mode="auto", bright_fetch=None):
    url, markers = SOURCES[source]
    if mode == "local":
        providers = [("firecrawl-local", local)]
    elif mode == "bright":
        providers = [("bright-data", bright_fetch)] if bright_fetch else []
    elif mode == "auto":
        providers = [("direct", direct), ("firecrawl-local", local)]
        if bright_fetch:
            providers.append(("bright-data", bright_fetch))
    else:
        raise ValueError("unknown acquisition mode")
    for name, fetch in providers:
        try:
            return Result(name, validate(fetch(url), markers))
        except Refused:
            raise
        except Unavailable:
            continue
    raise Unavailable("no validated acquisition")

def manifest(source, result):
    return {"source": source, "url": SOURCES[source][0], "status": "validated",
            "provider":result.provider, "sha256":hashlib.sha256(result.text.encode()).hexdigest(),
            "bytes":len(result.text.encode())}

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--source", choices=SOURCES, required=True)
    p.add_argument("--mode", choices=("auto","local","bright"), default="auto")
    p.add_argument("--report", type=pathlib.Path, required=True)
    p.add_argument("--approve-bright", action="store_true")
    p.add_argument("--bright-free-remaining", type=int)
    p.add_argument("--bright-observed-at")
    a = p.parse_args()
    observed = dt.datetime.fromisoformat(a.bright_observed_at) if a.bright_observed_at else None
    fetch = None
    if a.approve_bright:
        fetch = lambda url: bright(url, a.bright_free_remaining, observed, True)
    try:
        report = manifest(a.source, acquire(a.source, a.mode, fetch))
    except Unavailable as e:
        report = {"source": a.source, "status":"failed", "detail":str(e)}
    report["checked_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    a.report.parent.mkdir(parents=True, exist_ok=True)
    a.report.write_text(json.dumps(report, indent=2))
    print(json.dumps(report))
    return report["status"] != "validated"

if __name__ == "__main__":
    raise SystemExit(main())
