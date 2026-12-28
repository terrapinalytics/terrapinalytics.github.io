# Acquisition fallback pilot

The current CPI JSON and NCAA PDF pipeline remains the first choice for structured
sources. Existing Firecrawl Cloud monitors and their reserved budget are unchanged.

For reviewed public HTML sources, scripts/acquisition_fallback.py provides direct
HTML extraction -> Firecrawl Local -> an optional Bright Data Fetch API adapter.
The initial source allowlist is limited to example.com (smoke test) and BLS CPI
overview. Access denials, rate limits, and unexpected redirects stop the chain.
Source markers are minimum validation, not extraction accuracy guarantees. The
manifest contains a normalized text hash and byte count, never page content.
Hashes are provider-dependent; do not infer change when switching providers.

## Local pilot

The manual Acquisition fallback pilot workflow installs the pinned Firecrawl
Local 0.1.1 crate and caches its executable; installation can take several
minutes. It uses the public-only static mode and sets FIRECRAWL_CLOUD=off in
an isolated subprocess without keys, proxies or saved login. No search, crawl,
cloud fallback, paid services, or shopping data. No scheduled trigger or
production publication. The local pilot uses no Bright Data secret.

Run example in local mode first, then cpi-overview in auto mode. Inspect
the metadata artifact for validated status. Failure is not evidence of no
change. Browser rendering is deliberately not enabled until tested safely.

## Bright Data

Bright Data's Fetch API through its remote MCP web_fetch tool costs one credit
per successful public-page request on eligible free accounts (5,000/month,
shared, resetting on the first). It is not a hard free-tier stop: see
https://docs.brightdata.com/products/mcp-server/faqs and
https://brightdata.com/pricing. Never enable auto-recharge or add funds for
this pilot. Use BRIGHT_DATA_API_TOKEN only as a secret/environment variable,
never on the command line, in logs or in artifacts.

The Python adapter is implemented and exposed in a separate manual Bright Data
one-request pilot workflow on main only. It is not wired to an automatic job. Before each individual trial, verify live account eligibility, no funded
overage/auto-recharge, remaining free credits and the date/time. Reserve at
least 1,000 credits and require the balance observation to be less than 15
minutes old, in the current UTC month. Pass --approve-bright,
--bright-free-remaining and --bright-observed-at (ISO 8601 UTC timestamp).
One invocation can attempt at most one fetch; never retry until actual
consumption is reconciled. The manual workflow pins the optional Python SDK to mcp==1.28.0. It uses
only the example.com smoke-test source and the saved GitHub Actions secret.
For a dedicated smoke test use --source example --mode bright; for a
direct/local-first fallback use --mode auto. No live trial has yet been
performed. The manual balance gate is not a durable account-wide cap and does
not account for parallel/external Bright Data usage. Do not enable recurring
fallback until a verified read-only usage check and durable atomic budget
ledger are available, including all shared account usage.

Do not add retail URLs or store retail results in this public repository.
A later private D1 acquisition pilot may use the same interface only with
appropriate source permissions and a separate secret-bearing execution path.

## References

- https://github.com/firecrawl/firecrawl/blob/main/apps/local/README.md
- https://docs.rs/crate/firecrawl-local/0.1.1
- https://docs.brightdata.com/products/mcp-server/integrations/llamaindex
- https://docs.brightdata.com/products/mcp-server/faqs
