# Automated research production
The existing Monday source-check workflow generates the research-triage
artifact first, then produces a review-only research packet. No new weekly
workflow, paid API, model inference, secret, Cloudflare write, or publication
is required. A pull request tests the full calculation with committed sources
without invoking the existing external source checks. Weekly and manual runs
preserve the release checks. The existing data refresh and historical backfill
workflows remain authoritative for collection.

Packet contents:
- research-brief.md: evidence, candidate research leads, coverage, proposed editorial follow-up
- bid-model.json, bid-validation.csv, bid-research-leads.csv: machine-readable models and matched validation
- two standalone SVG charts suitable for editing or inclusion in articles
- manifest.json: input/code/output hashes, source as-of, method and changed sources

The model compares raw previous-three NCAA tournament bid frequency with
expanding-origin calibrated prior bid history and lagged revenue. The
fixed team cohort and mature fiscal revenue lag are not proof of real-time
data availability. The five recent eligible test seasons can be nonconsecutive;
2020 and prior windows containing 2020 are excluded. Treat school deviations
as exploratory leads, never a causal coach ranking.

An exact code/data cache hit verifies hashes and reuses the packet instead
of refitting. A miss retains a prior manifest when available and recomputes
with the new inputs. GitHub caches can be evicted, so missing prior state
is explicitly labeled baseline, not silently classified as unchanged.
Artifacts are retained ten days (enough for Wednesday review); archive
meaningful changed findings only, not repeated artifacts. No private
ratings or model panels are inputs. Do not auto-publish from any artifact.

Add independent workstreams by defining a new source schema, temporal
availability constraints, matched validation and editorial lead criteria.
Review outputs before including them in any public article. A successful
run does not imply that the upstream data refresh itself succeeded, or
that an anomaly is statistically significant.
