"""Bounded direct acquisition. No credentials, Firecrawl, or automatic publication."""
import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import pathlib
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request

MAX_BYTES = 25 * 1024 * 1024
SOURCES = {
    "cpi-u": ("https://api.bls.gov/publicAPI/v2/timeseries/data/CUUR0000SA0", "json"),
    "ncaa-attendance": ("https://s3.amazonaws.com/fs.ncaa.org/Docs/stats/football_records/Attend.pdf", "pdf"),
}
AGENT = "Terrapinalytics research source check (one request per source per scheduled run)"

class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Never follow redirects across hosts or to non-HTTPS.
        old, new = map(urllib.parse.urlsplit, (req.full_url, newurl))
        if new.scheme != "https" or new.netloc != old.netloc:
            raise ValueError("unexpected redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def parse(kind, data):
    if kind == "json":
        obj = json.loads(data)
        return obj
    if kind == "csv":
        rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))
        if not rows or not rows[0] or any(len(r) != len(rows[0]) for r in rows):
            raise ValueError("empty or ragged CSV")
        return {"columns": rows[0], "row_count": len(rows)-1}
    if kind == "pdf":
        if not data.startswith(b"%PDF-"):
            raise ValueError("not PDF")
        with tempfile.TemporaryDirectory() as td:
            path = pathlib.Path(td) / "source.pdf"
            path.write_bytes(data)
            out = subprocess.run(["pdftotext", "-layout", str(path), "-"],
                capture_output=True, check=True, timeout=60).stdout
        if not out.strip():
            raise ValueError("PDF has no extractable text; manual OCR needed")
        return {"extracted_text_sha256": digest(out), "extracted_text_bytes": len(out)}
    raise ValueError("unknown format")

def cpi(obj):
    if obj.get("status") != "REQUEST_SUCCEEDED":
        raise ValueError("BLS response unsuccessful")
    series = obj["Results"]["series"]
    if len(series) != 1 or series[0]["seriesID"] != "CUUR0000SA0":
        raise ValueError("unexpected BLS series")
    rows = []
    for row in series[0]["data"]:
        period = row["period"]
        if period not in {f"M{i:02d}" for i in range(1,14)}:
            continue
        value = float(row["value"])
        if not 0 < value < 1000:
            raise ValueError("invalid CPI value")
        rows.append({"year": int(row["year"]), "period": period, "value": value})
    if not rows or len({(r["year"], r["period"]) for r in rows}) != len(rows):
        raise ValueError("empty or duplicate CPI observations")
    return sorted(rows, key=lambda r: (r["year"], r["period"]))

def acquire(name, previous, now):
    url, kind = SOURCES[name]
    # Keep the cache URL constant, use BLS's default recent-years window.
    headers = {"User-Agent": AGENT, "Accept": "application/json" if kind=="json" else "application/pdf"}
    if previous and previous.get("url") == url:
        for key, header in (("etag","If-None-Match"),("last_modified","If-Modified-Since")):
            if previous.get(key):
                headers[header] = previous[key]
    opener = urllib.request.build_opener(SafeRedirect())
    try:
        with opener.open(urllib.request.Request(url, headers=headers), timeout=30) as res:
            data = res.read(MAX_BYTES+1)
            if len(data) > MAX_BYTES:
                raise ValueError("byte cap exceeded")
            parsed = parse(kind, data)
            summary = cpi(parsed) if name == "cpi-u" else parsed
            canonical = digest(json.dumps(summary, sort_keys=True).encode())
            record = {"url":url,"kind":kind,"as_of":now,"sha256":digest(data),
                      "semantic_sha256":canonical,"bytes":len(data),
                      "etag":res.headers.get("ETag"),"last_modified":res.headers.get("Last-Modified"),
                      "summary":summary}
            state = "unchanged" if previous and previous.get("semantic_sha256")==canonical else ("changed" if previous else "baseline")
            return record, state
    except urllib.error.HTTPError as e:
        if e.code == 304 and previous:
            return previous, "not_modified"
        raise

def run(cache, report, include_pdf):
    cache.mkdir(parents=True, exist_ok=True)
    report.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    statuses = {}
    names = ["cpi-u"] + (["ncaa-attendance"] if include_pdf else [])
    for name in names:
        dest = cache / (name + ".json")
        old = json.loads(dest.read_text()) if dest.exists() else None
        try:
            rec, status = acquire(name, old, now)
            dest.write_text(json.dumps(rec, indent=2))
            statuses[name] = {"status":status,"checked_at":now,**rec}
        except (OSError, ValueError, subprocess.SubprocessError, KeyError, TypeError) as e:
            statuses[name] = {"status":"failed","checked_at":now,"error":type(e).__name__,
                              "detail":str(e)[:300],"last_success":old.get("as_of") if old else None}
    (report / "manifest.json").write_text(json.dumps(statuses, indent=2))
    print(json.dumps({k:v["status"] for k,v in statuses.items()}))
    return any(v["status"]=="failed" for v in statuses.values())

if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--cache",type=pathlib.Path,required=True)
    p.add_argument("--report",type=pathlib.Path,required=True)
    p.add_argument("--attendance",action="store_true")
    a=p.parse_args()
    raise SystemExit(run(a.cache,a.report,a.attendance))
