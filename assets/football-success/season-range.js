/* Both football dashboards use inclusive season ranges. A blank end selects one year. */
function seasonRange(years, onChange, saved = new URLSearchParams(location.search)) {
  const start = document.getElementById('season');
  const end = document.getElementById('through');
  const latest = years.at(-1);
  const selectEnd = value => {
    end.replaceChildren(new Option('Same season', ''),
      ...years.filter(year => year > Number(start.value)).map(year => new Option(year, year)));
    end.value = [...end.options].some(option => option.value === String(value)) ? String(value) : '';
  };
  const set = (first, last = '') => {
    start.value = String(years.includes(Number(first)) ? first : latest);
    selectEnd(last);
  };
  start.replaceChildren(...years.slice().reverse().map(year => new Option(year, year)));
  if (saved.has('season') && !saved.get('season')) set(years[0], latest);
  else set(saved.get('season'), saved.get('through'));

  start.addEventListener('change', () => { selectEnd(end.value); onChange(); });
  end.addEventListener('change', onChange);
  return {
    values: () => years.filter(year => year >= Number(start.value) && year <= Number(end.value || start.value)),
    reset: () => set(latest),
    label: () => end.value ? `${start.value}–${end.value}` : start.value
  };
}

/* A failed seasonal request can be retried by revisiting the selection. */
function cacheSeason(loader) {
  const cached = new Map();
  return key => {
    if (!cached.has(key)) cached.set(key, loader(key).catch(error => {
      cached.delete(key);
      throw error;
    }));
    return cached.get(key);
  };
}
