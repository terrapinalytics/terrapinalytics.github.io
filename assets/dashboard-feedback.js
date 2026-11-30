(() => {
  const form = document.querySelector('.dashboard-feedback form');
  if (!form) return;
  const title = document.querySelector('h1.title')?.textContent.trim() || document.title;
  form.elements.namedItem('title').value = 'Dashboard suggestion: ' + title;
  form.addEventListener('formdata', ({formData}) => {
    const suggestion = formData.get('body').trim();
    const page = new URL(location.pathname, location.origin);
    formData.set('body', 'Dashboard: ' + page.href + '\n\n' + suggestion);
  });
})();
