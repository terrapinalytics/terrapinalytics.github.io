# Free-tier research processing
The existing Monday source check now runs a deterministic public data audit first.
It creates a ten-day research-triage artifact with source hashes, per-year field
coverage, finance scope review flags and a ranked MBB contract-evidence queue.
Inspect this before launching agent research. Read the audit even when a
subsequent external-source check fails. It does not infer missing values or
overwrite the finance panels. EADA/NCAA differences may be entirely legitimate;
a flag is not a finding of incorrect reporting. Cross-source matching uses
exact school names and fiscal years only, so aliases can reduce matching.
Contract coverage is for the latest evidence record at a school, not a current
coach/contract roster. No personal data, raw KenPom or paid API input is involved.

The historical backfill workflow runs once per year (February 15 UTC), on
relevant PRs, or manually. It downloads at most 26 small completed-season
schedule CSVs from the existing sportsdataverse release source (default 2016
through previous calendar year), with a 2 MB per-season size cap and coverage
checks. It uses standard free public-repository Linux runners, no CFBD/CBBD
tokens, Cloudflare operations, or Firecrawl. It computes an independent
regularized schedule-adjusted margin and validates simple next-season
predictions on common observations. The output is **not Sports Reference SRS,
not KenPom, and not coach-specific causal performance**. Eligibility is
observed game count, not verified FBS membership; no home-field adjustment.
2020 uneven schedules require a separately labeled reduced team-count gate (70 rather than 90); that season is omitted from all next-season validation target and predictor windows. Preserve the original historical
SRS series; never splice the new estimates into it. The archive and its
manifest are retained for 14 days; no automatic dataset publication occurs.
Review and promote authorized derived outputs into a versioned source
only after coverage and source rights are checked.

The annual schedule is deliberate: completed-season inputs need no daily
reruns. Public code and aggregates only; private coaching panels still require
an authorized private data source. Existing weekly review should use machine
results for priorities and only call GPT for new analyses or interpretation,
not routine joins, hashes, or backtests.
