/* Entries contain a value, visible label, and optional group. */
globalThis.DashboardOptions = (() => {
  const alphabetic = new Intl.Collator('en', {numeric: true, sensitivity: 'base'});
  const escape = value => String(value).replace(/[&<>"']/g, char =>
    ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[char]));
  function groups(items, category, label, groupOrder) {
    const buckets = new Map();
    for (const item of items) {
      const key = category(item);
      if (!buckets.has(key)) buckets.set(key, []);
      buckets.get(key).push(item);
    }
    return [...buckets].sort(([a], [b]) => groupOrder?.(a, b) || alphabetic.compare(a, b))
      .map(([key, rows]) => [key, rows.sort((a, b) => alphabetic.compare(label(a), label(b)))]);
  }
  function markup(entries, groupOrder) {
    const option = ([value, label]) => `<option value="${escape(value)}">${escape(label)}</option>`;
    const ungrouped = entries.filter(entry => !entry[2]).map(option).join('');
    return ungrouped + groups(entries.filter(entry => entry[2]), entry => entry[2], entry => entry[1], groupOrder)
      .map(([group, rows]) => `<optgroup label="${escape(group)}">${rows.map(option).join('')}</optgroup>`).join('');
  }
  return {groups, markup};
})();
