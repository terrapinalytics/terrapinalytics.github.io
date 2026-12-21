# Shared research platform (phase 1)

The existing Pages publication/refresh workflows remain authoritative. This additive pipeline builds a local relational warehouse and small JSON summaries on every existing publication run, without querying upstream APIs or consuming Firecrawl credits. No new scheduled workflow is needed.

## Rebuild and validate

From the repository root, with Python 3 and Node 22:

```sh
python tests/test_research_pipeline.py
node --test tests/research-api.test.cjs
python scripts/research_pipeline.py --out /tmp/terra-snapshots --db /tmp/terra-research.sqlite
```

Choose a fresh SQLite path for each rebuild. It is never published or committed. The published data is limited to the small, derived JSON files at `/assets/research/`: catalog, quality, finance-coverage, contracts and backtest. The existing release verifier hashes them. Freshness indicators use source dates, not the build date; stale indicators are advisory since leagues have off-seasons. Duplicate keys, invalid numeric values, missing source files and invalid date ranges fail the build. Inputs retain content hashes. Finance records preserve provider, status, original payload and source URL. A blank amount is distinct from zero. Do not join schools across sources without checking the names/aliases and fiscal-versus-season definitions.

The warehouse is initially populated from existing public FBS EADA and NCAA panels, public CBB school-season summaries, historical FBS SRS ranks, coaching carousel leads, source registry, compensation conflicts, and a small contract evidence pilot. It intentionally does not ingest raw licensed rating data, private research files or credentials. Source-specific payloads are retained for traceability. Contract announcements are historical evidence, not current executed contracts. Missing salary or buyout values are null. The prior source registry is a lead list; new contract terms require verification against primary documentation, with dates, compensation basis, and amendments kept separately. Do not treat team/coaching pool compensation as an individual coach's salary.

## Cloudflare D1 and API activation

SQLite uses the D1-compatible schema in `research-platform/schema.sql`. Use a new dedicated D1 database, not the existing archive or confidence-picks database. No Cloudflare resource is created by the pipeline. Before remote activation, confirm the account is on an appropriate free plan, current usage and billing controls (the connector lacks Billing Read). Prepare bounded SQL batches locally with `python scripts/export_research_d1.py /tmp/terra-research.sqlite /tmp/terra-d1-batches`. These preserve keys, insert new records, update only changed fields and never delete records. The export is capped at 15,000 source rows by default, and each file at 250 upsert statements. Apply the schema and a limited test batch first, compare counts/checksums, then import remaining batches only with confirmed quota headroom. Batch size is not a statement of billed writes; count index updates. Keep actual daily writes (including indexes) below 80,000 and reads below 4 million across the account. Do not automate full replacement uploads. Use the generated local SQLite for expensive joins and simulations. Current source data is small; keep raw game data in existing compressed snapshots.

The separate Worker in `services/research-api` is opt-in: five fixed read-only paths under `/v1/`, no arbitrary SQL or upstream URLs, no new secrets, no KV writes. It caches public summaries for five minutes at the edge; static Pages URLs remain the default and fallback. Its cache is per location, not globally single-flight. It is not a replacement for the existing live basketball Worker, which already uses a shared Durable Object and WebSockets. Do not deploy the Worker until plan/usage controls are confirmed. Public incoming requests count toward the shared quota even when cached; avoid unnecessary proxied calls.

Published free limits: [D1](https://developers.cloudflare.com/d1/platform/pricing/), [Workers](https://developers.cloudflare.com/workers/platform/pricing/). GitHub Actions uses existing standard Linux runners on the public repository; no new scheduled job, paid runner, artifact retention or paid API is introduced.

## Statistical model validation

The pilot predicts annual FBS SRS **rank** (not rating points) using previous-season rank and the mean of the preceding three consecutive seasons. Compare both models on the same held-out school-seasons, strictly using data prior to the predicted year. Output includes sample size and mean absolute error overall and by year. This historical SRS source currently ends in 2015; selection and changing FBS membership affect interpretation. It is a reproducible baseline, not a coaching-impact or causal model and not a substitute for KPOE/CSOE. A second pilot predicts NCAA tournament bids from the public CBB school-season panel using previous-season bid status versus three-season bid rate, scored by Brier loss on identical observations. It excludes 2020 and missing outcomes. Next: add the audited private coach-tenure and ratings panels to an authorized private workflow, separate recruiting/finance features by their availability date, and evaluate out-of-sample job transitions and uncertainty. Never publish raw proprietary ratings.
