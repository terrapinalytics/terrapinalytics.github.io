const search = document.querySelector('#search');
const conference = document.querySelector('#conference');
const category = document.querySelector('#category');
const includeHockey = document.querySelector('#include-hockey');
let sortKey = 'total';
const results = document.querySelector('#results');
const count = document.querySelector('#count');

const currency = new Intl.NumberFormat('en-US', {
  style: 'currency', currency: 'USD', minimumFractionDigits: 0, maximumFractionDigits: 0,
});
const integer = new Intl.NumberFormat('en-US');
const dollars = value => value === '' ? 'Unverified' : currency.format(Number(value));
const escape = value => String(value).replace(/[&<>"']/g, char => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
})[char]);
const roundMoneyInText = value => value.replace(/\$(\d[\d,]*\.\d+)\b/g, (_, amount) => currency.format(Number(amount.replaceAll(',', ''))));
const pairs = entries => entries.map(([name, value]) =>
  `<dt>${escape(name)}</dt><dd>${escape(value)}</dd>`).join('');
let direction = -1;

function fillOptions(select, key) {
  for (const label of [...new Set(schools.map(row => row[key]))].sort()) {
    select.add(new Option(label, label));
  }
}

function sourceLinks(row, fields) {
  const seen = new Set();
  const links = [];
  for (const [key, label] of fields) {
    const urls = row[key].split(' | ').filter(url => /^https?:\/\//.test(url));
    for (const [index, url] of urls.entries()) {
      if (seen.has(url)) continue;
      seen.add(url);
      const title = urls.length > 1 ? `${label} ${index + 1}` : label;
      links.push(`<li><a href="${escape(url)}" target="_blank" rel="noopener">${escape(title)}</a></li>`);
    }
  }
  return links.length ? `<details class="sources"><summary>Sources</summary><ul>${links.join('')}</ul></details>` : '';
}

function pricingAssumption(row) {
  const note = row.fee_notes;
  if (row.school === 'Oklahoma State') return '15-credit block basis in each of two terms';
  if (note.includes('30 credits')) return '15 credits per term × 2';
  if (row.school === 'Texas Tech') return 'Two full-time terms at the per-term fee cap';
  if (row.school === 'Colorado') return '2026 entering cohort, two regular terms';
  return 'Full-time undergraduate, two regular terms';
}

function feeDetails(row) {
  const feeFields = [
    ['Illustration', pricingAssumption(row)],
    ['Mandatory athletics charge used', dollars(row.annual_athletics_fee_used_usd)],
    ['Published annual fee or component', dollars(row.published_fee_or_component_usd)],
    ['Fee basis', row.fee_basis],
    ['Schedule period', row.fee_schedule_period === 'current_undated' ? 'Current source, undated' : row.fee_schedule_period || 'Unverified'],
    ['FY2025 NCAA student-fee revenue', row.fy2025_reported_student_fee_revenue_usd === '' ? 'Unavailable' : dollars(row.fy2025_reported_student_fee_revenue_usd)],
  ];
  const proxy = Number(row.fy2025_enrollment_proxy_fee_usd);
  const revenue = Number(row.fy2025_reported_student_fee_revenue_usd);
  if (proxy > 0 && revenue > 0) {
    const enrollment = Math.round(revenue / proxy);
    if (Math.abs(revenue / enrollment - proxy) < .001) {
      feeFields.push(['FY2025 enrollment proxy', `About ${integer.format(enrollment)} students`]);
    }
    feeFields.push(['FY2025 estimated amount per student', dollars(proxy)]);
  }
  if (row.school === 'Houston') {
    feeFields.push(['FY2027 advisory enrollment base', '45,375 students']);
    feeFields.push(['FY2027 advisory operating allocation', '$4,187,322']);
  }
  return `<section class="panel"><h2>Tuition and mandatory fees</h2><dl>${pairs(feeFields)}</dl>
    <p>${escape(roundMoneyInText(row.fee_notes))}</p>
    ${sourceLinks(row, [['fee_schedule_source', 'Tuition and fee schedule'], ['fee_detail_source', 'Fee detail'], ['finance_source', 'Athletics finance'], ['historical_ncaa_source', 'FY2024 athletics finance'], ['enrollment_proxy_source', 'IPEDS enrollment']])}</section>`;
}

function ticketDetails(row) {
  const low = dollars(row.annual_ticket_cost_or_priced_subset_usd);
  const price = row.ticket_range_upper_usd ? `${low}–${dollars(row.ticket_range_upper_usd)}` : low;
  const fields = [['Category', row.category], [includeHockey.checked ? 'Current ticket price' : 'Current price under this filter', price], ['Price coverage', row.ticket_status]];
  return `<section class="panel"><h2>Student ticket options</h2><dl>${pairs(fields)}</dl>
    <p class="package">${escape(roundMoneyInText(row.student_ticket_package))}</p><p>${escape(roundMoneyInText(row.ticket_scope))}</p>
    ${row.historical_ticket_note ? `<p>${historicalTicket(row)} ${escape(row.historical_ticket_note)}</p>` : ''}
    ${row.hockey_ticket_scope ? `<p><strong>Hockey.</strong> ${escape(row.hockey_ticket_scope)}</p>` : ''}
    ${sourceLinks(row, [['ticket_sources', 'Ticket policy'], ['historical_ticket_sources', 'Outdated ticket price source'], ['hockey_source', 'Hockey policy']])}</section>`;
}

function yearMark(year) {
  return `<sup class="historical-mark" title="Historical: ${escape(year)}">${escape(year)}</sup>`;
}

function historicalFee(row) {
  const amounts = [row.fy2024_reported_student_fee_revenue_usd, row.fy2025_reported_student_fee_revenue_usd];
  if (row.historical_review !== 'Yes' || amounts.some(amount => amount === '')) return '';
  const value = amounts[0] === amounts[1] ? dollars(amounts[0]) : amounts.map(dollars).join(' / ');
  return `<small class="historical-value" title="Institution-wide NCAA student-fee revenue">${escape(value)}${yearMark('FY24–25')}</small>`;
}

function historicalTicket(row) {
  if (!row.historical_ticket_price) return '';
  return `<small class="historical-value">${escape(row.historical_ticket_price)}${yearMark(row.historical_ticket_season)}</small>`;
}

function withoutHockey(row) {
  if (includeHockey.checked || !Number(row.hockey_included_usd)) return row;
  const result = {...row};
  for (const key of ['display_ticket_usd','display_ticket_upper_usd','display_subtotal_usd','display_subtotal_upper_usd']) {
    if (row[key] !== '') result[key] = String(Number(row[key]) - Number(row.hockey_included_usd));
  }
  if (row.historical_ticket_used !== 'Yes' && row.annual_ticket_cost_or_priced_subset_usd !== '') {
    result.annual_ticket_cost_or_priced_subset_usd = result.display_ticket_usd;
    result.ticket_range_upper_usd = result.display_ticket_upper_usd;
  }
  return result;
}

function schoolRow(row) {
  const total = row.display_subtotal_usd;
  const range = row.display_subtotal_upper_usd;
  const usingHistory = row.historical_ticket_used === 'Yes';
  const approx = usingHistory ? '≈' : '';
  const date = usingHistory ? yearMark(row.historical_ticket_season) : '';
  const bound = usingHistory && row.historical_ticket_price.startsWith('From ') ? '+' : '';
  const cost = range ? `${dollars(total)}–${dollars(range)}` : dollars(total);
  const partial = row.total_status.startsWith('Incomplete');
  const estimated = row.price_is_approximate === 'True';
  const status = partial && estimated ? 'Est. subtotal' : partial ? 'Subtotal' : estimated ? 'Estimated' : '';
  const fee = dollars(row.annual_athletics_fee_used_usd);
  const ticket = dollars(row.display_ticket_usd);
  const ticketRange = row.display_ticket_upper_usd ? `${ticket}–${dollars(row.display_ticket_upper_usd)}` : ticket;
  const short = amount => amount === 'Unverified' ? '<span title="Unverified">—</span>' : escape(amount);
  const id = 'school-' + schools.findIndex(original => original.school === row.school);
  return `<tr class="school">
      <th scope="row"><button class="school-name row-disclosure" type="button" data-toggle-school="${escape(row.school)}" aria-controls="${id}" aria-expanded="false">${TeamLogos.label(row.school)}</button></th>
      <td class="conference">${escape(row.conference)}</td>
      <td class="amount">${short(fee)}${historicalFee(row)}</td>
      <td class="amount">${approx}${short(ticketRange)}${bound}${date}${usingHistory ? '' : historicalTicket(row)}</td>
      <td class="amount">${approx}${short(cost)}${bound}${date}${!usingHistory && status ? `<span class="status">${status}</span>` : ''}</td>
    </tr><tr class="detail-row" id="${id}" data-school="${escape(row.school)}" hidden><td colspan="5">
      <div class="breakout">${feeDetails(row)}${ticketDetails(row)}</div>
    </td></tr>`;
}

const sortFields = {
  total: 'display_subtotal_usd',
  fee: 'annual_athletics_fee_used_usd',
  ticket: 'display_ticket_usd',
};

function render() {
  const expanded = new Set([...results.querySelectorAll('.detail-row:not([hidden])')].map(el => el.dataset.school));
  const query = search.value.trim().toLowerCase();
  const visible = schools.filter(row =>
    row.school.toLowerCase().includes(query) &&
    (!conference.value || row.conference === conference.value) &&
    (!category.value || row.category === category.value)).map(withoutHockey);
  const field = sortFields[sortKey];
  visible.sort((a, b) => {
    if (!field) return direction * a[sortKey].localeCompare(b[sortKey]) || a.school.localeCompare(b.school);
    return Number(a[field] === '') - Number(b[field] === '') ||
      direction * (Number(a[field]) - Number(b[field])) || a.school.localeCompare(b.school);
  });
  for (const button of document.querySelectorAll('[data-sort-column]')) {
    if (button.dataset.sortColumn === sortKey) button.parentElement.setAttribute('aria-sort', direction === 1 ? 'ascending' : 'descending');
    else button.parentElement.removeAttribute('aria-sort');
  }
  count.textContent = `${visible.length} of ${schools.length} schools`;
  results.innerHTML = visible.length ? visible.map(schoolRow).join('') : '<tr><td colspan="5" class="empty">No schools match these filters.</td></tr>';
  for (const element of results.querySelectorAll('[data-toggle-school]')) {
    const open = expanded.has(element.dataset.toggleSchool);
    element.setAttribute('aria-expanded', String(open));
    document.getElementById(element.getAttribute('aria-controls')).hidden = !open;
  }
}

fillOptions(conference, 'conference');
fillOptions(category, 'category');
search.addEventListener('input', render);
for (const select of [conference, category, includeHockey]) select.addEventListener('change', render);
for (const button of document.querySelectorAll('[data-sort-column]')) button.addEventListener('click', () => {
  const key = button.dataset.sortColumn;
  direction = key === sortKey ? -direction : sortFields[key] ? -1 : 1;
  sortKey = key;
  render();
});
results.addEventListener('click', event => {
  const button = event.target.closest('[data-toggle-school]');
  if (!button) return;
  const detail = document.getElementById(button.getAttribute('aria-controls'));
  detail.hidden = !detail.hidden;
  button.setAttribute('aria-expanded', String(!detail.hidden));
});
render();
