# Pacecrest website

Live: https://pacecrest.pages.dev/

## How it updates

`.github/workflows/website.yml` runs when a release is published, edited or
deleted (and every 6 hours as a fallback). It reads GitHub Releases, writes the
version, date, size, SHA-256 and "What's new" into the page, and publishes it to
Cloudflare Pages. The download button always points at the latest installer.

Release notes: use `**Heading**` lines and `-` bullets; the first heading is the
title. A heading with "fix" lists fixes, "better" or "faster" lists
improvements. To write an entry yourself, add its tag to `releases.json`.
Feature descriptions are in `src/index.html` and are not generated.

## One-time setup

1. **Cloudflare token** (dash.cloudflare.com, My Profile, API Tokens): custom
   token with only *Account > Cloudflare Pages > Edit*. Save it in GitHub,
   Settings > Secrets and variables > Actions, as secret `CLOUDFLARE_API_TOKEN`.
2. **Mailer:** in Google Drive create a Sheet. At script.google.com create a
   project, paste `contact-mailer/Code.gs`, and set the script properties
   `MAILER_KEY` (a long random text), `NOTIFY_TO` and `SHEET_ID`. Run
   `sendTest` once, then Deploy > Web app, execute as *Me*, access *Anyone*.
   Use a different Gmail from `NOTIFY_TO`, so the mail arrives as new mail.
3. **Turnstile** (Cloudflare, Turnstile, Add widget, host `pacecrest.pages.dev`):
   save the site key in GitHub as variable `TURNSTILE_SITE_KEY`.
4. **Pages secrets** (Workers & Pages, pacecrest, Settings, Variables and
   Secrets): `TURNSTILE_SECRET`, `MAILER_URL` (the web app URL) and `MAILER_KEY`.
5. GitHub, Actions, Website, **Run workflow**.

## Build locally

    python3 website/build.py

Output: `website/dist`. Python 3.9 or newer, no packages. Do not deploy by zip
upload any more: it leaves out the contact form's function in `functions/`.
