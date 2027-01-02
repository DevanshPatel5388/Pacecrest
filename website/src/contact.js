(() => {
  const form = document.getElementById('contact');
  const status = document.getElementById('status');
  const button = form.querySelector('button');
  if (!form.dataset.key) {
    button.disabled = true;
    status.textContent = 'The form is not open yet. Please check back soon.';
    return;
  }
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!form.reportValidity()) return;
    button.disabled = true;
    status.textContent = 'Sending…';
    try {
      const reply = await fetch('/api/contact', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(Object.fromEntries(new FormData(form))),
      });
      const result = await reply.json();
      if (!reply.ok) throw new Error(result.error);
      form.reset();
      status.textContent = 'Thank you. Your message was sent.';
    } catch (error) {
      status.textContent = error.message || 'The message was not sent. Please try again.';
    } finally {
      window.turnstile?.reset();
      button.disabled = false;
    }
  });
})();
