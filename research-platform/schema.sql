-- Additive, identical SQLite/D1 schema. Source-specific names are retained; no fuzzy joins.
CREATE TABLE IF NOT EXISTS finance (
 source TEXT NOT NULL, school TEXT NOT NULL, fiscal_year INTEGER NOT NULL,
 status TEXT NOT NULL, source_url TEXT, revenue REAL, expenditure REAL,
 football_coach_compensation REAL, payload TEXT NOT NULL,
 PRIMARY KEY(source,school,fiscal_year)
);
CREATE TABLE IF NOT EXISTS cbb_season (
 school TEXT NOT NULL, season_end INTEGER NOT NULL, payload TEXT NOT NULL,
 PRIMARY KEY(school,season_end)
);
CREATE TABLE IF NOT EXISTS srs_rank (
 school TEXT NOT NULL, season INTEGER NOT NULL, rank INTEGER NOT NULL CHECK(rank>0),
 PRIMARY KEY(school,season)
);
CREATE TABLE IF NOT EXISTS contract_evidence (
 school TEXT NOT NULL, sport TEXT NOT NULL, coach TEXT NOT NULL, announced TEXT NOT NULL,
 source_url TEXT NOT NULL, evidence_type TEXT NOT NULL, term TEXT,
 annual_pay_usd REAL, buyout_usd REAL, notes TEXT NOT NULL,
 contract_total_usd REAL, term_years INTEGER,
 PRIMARY KEY(school,sport,coach,announced,source_url)
);
CREATE TABLE IF NOT EXISTS coaching_lead (
 school TEXT NOT NULL, coach TEXT NOT NULL, as_of TEXT NOT NULL, payload TEXT NOT NULL,
 PRIMARY KEY(school,coach,as_of)
);
CREATE TABLE IF NOT EXISTS source_registry (
 source_id TEXT PRIMARY KEY, payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS compensation_conflict (
 school TEXT NOT NULL, fiscal_year INTEGER NOT NULL, field TEXT NOT NULL,
 comparison_source_id TEXT NOT NULL, payload TEXT NOT NULL,
 PRIMARY KEY(school,fiscal_year,field,comparison_source_id)
);
