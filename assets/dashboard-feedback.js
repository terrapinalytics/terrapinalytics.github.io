(() => {
  const form = document.querySelector('.dashboard-feedback form');
  if (!form) return;
  const field = form.elements.namedItem('suggestion');
  const button = form.querySelector('button');
  const status = form.querySelector('.feedback-status');
  const dashboard = location.pathname.split('/').pop().replace(/\.html$/, '');
  const endpoint = 'https://terrapinalytics-basketball-feed.terrapinalytics.workers.dev/dashboard-feedback';
  button.disabled = false;
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const suggestion = field.value.trim();
    if (!suggestion) {
      status.textContent = 'Enter a suggestion before sending.';
      field.focus();
      return;
    }
    button.disabled = field.readOnly = true;
    status.textContent = 'Sending…';
    try {
      const response = await fetch(endpoint, {
        method: 'POST',
        credentials: 'omit',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({dashboard, suggestion}),
        signal: AbortSignal.timeout(12000)
      });
      if (response.status === 429) {
        status.textContent = 'Please wait a minute and try again.';
        return;
      }
      if (response.status !== 201) throw new Error('Submission failed');
      form.reset();
      status.textContent = 'Thanks. Your suggestion was sent.';
    } catch {
      status.textContent = 'We couldn’t confirm delivery. Your suggestion is still here if you want to try again.';
    } finally {
      button.disabled = field.readOnly = false;
    }
  });
})();
