"""Build additional series from school-level inputs in the rendered explorer."""
import csv
import io
import json
from collections import defaultdict
from importlib import import_module
from pathlib import Path
from statistics import median
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
FOLDER = Path('assets/finance/escalation')
POWER = {'ACC', 'Big Ten', 'Big 12', 'SEC'}
INDEPENDENT = {'Independent', 'Independents', 'FBS Independents'}
build_series = import_module('build-fbs-spending-series').build_series
explorer = import_module('build-spending-explorer')


def basketball(archive, roster, cpi):
    with archive.open('normalized/eada_finances.csv') as handle:
        rows = list(csv.DictReader(io.TextIOWrapper(handle, encoding='utf-8')))
    for field, name in [('mens_basketball_expenditure_usd', 'Men’s basketball'),
                        ('womens_basketball_expenditure_usd', 'Women’s basketball')]:
        values = defaultdict(lambda: defaultdict(dict))
        for row in rows:
            year = int(row['fiscal_year'])
            match = roster.get((year, row['unitid']))
            amount = float(row[field] or 0)
            if not match or amount <= 0:
                continue
            school, conference = match
            cohorts = ['FBS']
            if conference in POWER or school == 'Notre Dame':
                cohorts.append('Power Four')
            elif conference not in INDEPENDENT:
                cohorts.append('Group of Six')
            for cohort in cohorts:
                year_values = values[cohort][year]
                if school in year_values and year_values[school] != amount:
                    raise ValueError(f'Conflicting EADA report for {school}, FY{year}, {field}')
                year_values[school] = amount
        for cohort, series in values.items():
            for point in build_series('EADA', name, 'Sports', cohort, series, cpi):
                point['notes'] += ' Team-allocated EADA expenses. Power Four includes Notre Dame.'
                yield point


def game_expenses(archive, cpi):
    with archive.open('normalized/ncaa_mfrs_finances.csv') as handle:
        amounts = {}
        for row in csv.DictReader(io.TextIOWrapper(handle, encoding='utf-8')):
            if row['fiscal_year'] != '2025' or not row['game_expenses_and_travel_usd']:
                continue
            if row['school'] in amounts:
                raise ValueError(f"Duplicate game-expense report for {row['school']}")
            amounts[row['school']] = float(row['game_expenses_and_travel_usd'])
    return {
        'series_id': 'NCAA game expenses and travel snapshot|FBS', 'cohort': 'FBS',
        'series': 'Game expenses and travel (FY2025 snapshot)', 'source': 'NCAA / Knight-Newhouse',
        'group': 'Spending categories', 'unit': 'dollars-only', 'fiscal_year': 2025,
        'median_nominal_usd': median(amounts.values()), 'reporting_schools': len(amounts),
        'run_start_year': 2025, 'cpi_u': cpi[2025],
        'notes': 'Reporting-school median. Postseason expense reporting changed in FY2025. Snapshot with no growth rate.',
    }


def build(site):
    path = site / FOLDER / 'explorer.html'
    if not path.is_file():
        return
    with (ROOT / FOLDER / 'explorer_series.csv').open(encoding='utf-8', newline='') as handle:
        reader = csv.DictReader(handle)
        fields, existing = reader.fieldnames, list(reader)
    cpi = {int(row['fiscal_year']): row['cpi_u'] for row in existing if row['cpi_u']}
    with (ROOT / 'assets/finance/fbs_eada_finances_FY2001_FY2025.csv').open(encoding='utf-8', newline='') as handle:
        roster = {(int(row['fiscal_year']), row['unitid']): (row['school'], row['conference_current'])
                  for row in csv.DictReader(handle) if row['unitid']}
    with ZipFile(ROOT / 'assets/coaching/supporting_data.zip') as archive:
        additions = list(basketball(archive, roster, cpi))
        additions.append(game_expenses(archive, cpi))
    csv_path = path.with_name('explorer_series.csv')
    with csv_path.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(additions)
        writer.writerows(existing)
    payload = json.dumps(explorer.read_dataset(csv_path), ensure_ascii=False, allow_nan=False,
                         separators=(',', ':')).replace('<', r'\u003c')
    html, count = explorer.DATASET.subn(lambda m: m[1] + payload + m[3], path.read_text(encoding='utf-8'))
    if count != 1:
        raise ValueError('Expected one embedded spending dataset')
    path.write_text(html, encoding='utf-8')
