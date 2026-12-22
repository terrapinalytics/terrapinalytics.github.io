"""Read-only quota checks; public workflow output never includes account usage or IDs."""
import datetime as dt
import json
import os
import sys
import urllib.request

UTC = dt.timezone.utc
WARN = .75
TARGET = .80

def request(url, token, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, headers={"Authorization": "Bearer "+token, "Content-Type":"application/json", "User-Agent":"quota-watch/1"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.load(resp)

def ratio(value, limit):
    if not isinstance(value, (int,float)) or isinstance(value,bool) or not isinstance(limit,(int,float)) or limit <= 0 or value < 0:
        raise ValueError("unexpected metric")
    return value/limit

def firecrawl_risk(d, now):
    cap = d["planCredits"]
    remaining = d["remainingCredits"]
    used = max(0, cap - remaining)
    actual = ratio(used,cap)
    if actual >= WARN:
        return True
    start = dt.datetime.fromisoformat(d["billingPeriodStart"].replace("Z","+00:00"))
    end = dt.datetime.fromisoformat(d["billingPeriodEnd"].replace("Z","+00:00"))
    elapsed = (now-start).total_seconds()
    full = (end-start).total_seconds()
    if full <= 0 or not 0 <= elapsed <= full:
        raise ValueError("invalid billing period")
    # Ignore unstable extrapolations in the first three days.
    return elapsed >= 3*86400 and actual*full/elapsed >= TARGET

def firecrawl(now):
    d = request("https://api.firecrawl.dev/v2/team/credit-usage",os.environ["FIRECRAWL_API_KEY"])
    if d.get("success") is not True:
        raise ValueError("unverified response")
    return firecrawl_risk(d["data"],now)

WORKER_QUERY = """query($tag: string!, $start: Time!, $end: Time!) {
 viewer { accounts(filter:{accountTag:$tag}) {
 workersInvocationsAdaptive(limit:1,filter:{datetime_geq:$start,datetime_lt:$end}) {sum {requests}}
 } } }"""
D1_QUERY = """query($tag: string!, $day: Date!) {
 viewer { accounts(filter:{accountTag:$tag}) {
 d1AnalyticsAdaptiveGroups(limit:1,filter:{date:$day}) {sum {rowsRead rowsWritten}}
 } } }"""
def graphql(query, variables, dataset):
    d=request("https://api.cloudflare.com/client/v4/graphql",os.environ["CLOUDFLARE_ANALYTICS_TOKEN"],{"query":query,"variables":variables})
    if d.get("errors"):
        raise ValueError("analytics API error")
    accounts=d["data"]["viewer"]["accounts"]
    if len(accounts)!=1:
        raise ValueError("account not verified")
    rows=accounts[0][dataset]
    # An explicit empty group response may indicate no invocations but is not
    # counted as confirmed zero in this audit.
    if len(rows)!=1 or not isinstance(rows[0].get("sum"),dict):
        raise ValueError("metric missing")
    return rows[0]["sum"]

def cloudflare(now, dataset):
    tag=os.environ["CLOUDFLARE_ACCOUNT_ID"]
    start=now.replace(hour=0,minute=0,second=0,microsecond=0)-dt.timedelta(days=1)
    end=start+dt.timedelta(days=1)
    # Previous complete UTC day, not a month-level consumption extrapolation.
    if dataset=="workers":
        v=graphql(WORKER_QUERY,{"tag":tag,"start":start.isoformat(),"end":end.isoformat()},"workersInvocationsAdaptive")
        return ratio(v["requests"],100000)>=WARN
    v=graphql(D1_QUERY,{"tag":tag,"day":start.date().isoformat()},"d1AnalyticsAdaptiveGroups")
    return ratio(v["rowsRead"],5000000)>=WARN or ratio(v["rowsWritten"],100000)>=WARN

def self_test():
    now=dt.datetime(2026,12,20,tzinfo=UTC)
    base={"planCredits":1000,"billingPeriodStart":"2026-12-01T00:00:00Z","billingPeriodEnd":"2027-01-01T00:00:00Z"}
    assert not firecrawl_risk(dict(base,remainingCredits=900),now)
    assert firecrawl_risk(dict(base,remainingCredits=250),now)
    assert firecrawl_risk(dict(base,remainingCredits=450),now) # projected above target
    assert not firecrawl_risk(dict(base,remainingCredits=1100),now)
    try: ratio(None,100)
    except ValueError: pass
    else: raise AssertionError("missing usage accepted")
    print("Quota threshold and missing-metric tests passed.")

def main():
    now=dt.datetime.now(UTC)
    alert=False
    for label, check in [("Firecrawl",lambda:firecrawl(now)),("Workers",lambda:cloudflare(now,"workers")),("D1",lambda:cloudflare(now,"d1"))]:
        try:
            risky=check()
            alert |= risky
            print(f"{label}: {'threshold reached or projected' if risky else 'below threshold'}")
        except Exception:
            alert=True
            print(f"{label}: unverified (check credential, access, or response)")
    # Failure-only GitHub workflow notifications are the delivery channel;
    # no numeric account metrics, keys, account identifiers, or raw errors logged.
    return int(alert)

if __name__=="__main__":
    if "--self-test" in sys.argv: self_test()
    else: sys.exit(main())
