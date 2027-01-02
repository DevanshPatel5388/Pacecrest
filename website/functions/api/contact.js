/**
 * @file contact.js
 * @brief Cloudflare Pages Function behind the contact form.
 *
 * Checks the input and the Turnstile token, then hands the message to the Google
 * Apps Script mailer. Secrets (set in the Pages project, never in the code):
 * TURNSTILE_SECRET, MAILER_URL, MAILER_KEY.
 */
const LIMITS = { name: 100, email: 200, reason: 60, message: 4000 };

/** @brief A JSON reply with the given status. */
const answer = (status, body) => Response.json(body, { status, headers: { 'Cache-Control': 'no-store' } });

/**
 * @brief Handle one message from the form.
 * @param context Pages Function context with the request and the secrets.
 * @return 200 when the mailer stored the message, otherwise an error with a reason.
 */
export async function onRequestPost({ request, env }) {
  if (!env.TURNSTILE_SECRET || !env.MAILER_URL || !env.MAILER_KEY) {
    return answer(503, { error: 'The form is not set up yet.' });
  }
  if (request.headers.get('Origin') !== new URL(request.url).origin) {
    return answer(403, { error: 'This request was not accepted.' });
  }
  if (Number(request.headers.get('Content-Length') || 0) > 20000) {
    return answer(413, { error: 'The message is too long.' });
  }
  let data;
  try {
    data = await request.json();
  } catch {
    return answer(400, { error: 'The message could not be read.' });
  }
  if (data?.website) return answer(200, { ok: true }); // Only a bot fills the hidden field.

  const message = {};
  for (const [field, limit] of Object.entries(LIMITS)) {
    const value = typeof data?.[field] === 'string' ? data[field].trim() : '';
    if (!value || value.length > limit) return answer(400, { error: `Please check the ${field} field.` });
    message[field] = value;
  }
  if (!/^[^\s@<>,;]+@[^\s@<>,;]+\.[^\s@<>,;]+$/.test(message.email)) {
    return answer(400, { error: 'Please check the email address.' });
  }

  const check = await fetch('https://challenges.cloudflare.com/turnstile/v0/siteverify', {
    method: 'POST',
    body: new URLSearchParams({
      secret: env.TURNSTILE_SECRET,
      response: String(data['cf-turnstile-response'] || ''),
      remoteip: request.headers.get('CF-Connecting-IP') || '',
    }),
  });
  if (!(await check.json()).success) return answer(403, { error: 'The spam check failed. Please try again.' });

  try {
    const sent = await fetch(env.MAILER_URL, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ key: env.MAILER_KEY, ...message }),
    });
    if ((await sent.json()).ok) return answer(200, { ok: true });
  } catch {
    // Falls through to the reply below.
  }
  return answer(502, { error: 'The message was not sent. Please try again later.' });
}
