# Pacecrest website

Live: https://pacecrest.pages.dev/

## Build

    python3 website/build.py

Output: `website/dist`. Python 3.9 or newer, no packages. The build warns when the
page no longer matches the latest GitHub release.

## Deploy (Cloudflare Pages, direct upload)

Zip the contents of `website/dist`, then in Cloudflare open Workers & Pages,
`pacecrest`, Create deployment. Choose a preview branch name to review first,
and production only after approval.

## Source

`src/index.html` is the prerendered page and its bundled scripts; the original
component source is not in this repository. Style changes go in `src/polish.css`.

## Known limits

- Release details in the page are not updated automatically.
- Scripts load on first interaction or shortly after load; a very early click
  on a slow connection may need a second click.
