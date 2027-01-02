#!/usr/bin/env python3
"""Build website/src into website/dist for Cloudflare Pages (standard library only).

Release details (version, date, size, SHA-256 and the "What's new" list) come
from GitHub Releases at build time. The build fails, and the live site stays as
it is, when GitHub cannot be read or the latest release has no installer.
"""
import base64, datetime, hashlib, html as htmllib, json, os, pathlib, re, shutil, sys, urllib.request

ROOT = pathlib.Path(__file__).parent
SRC, DIST = ROOT / "src", ROOT / "dist"
SITE = "https://pacecrest.pages.dev/"
REPO = "DevanshPatel5388/Pacecrest"
API = f"https://api.github.com/repos/{REPO}/releases?per_page=30"
INSTALLER = "Pacecrest-Setup.exe"
MAX_ENTRIES = 12
ARROW = ('<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" '
         'stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
         'class="lucide lucide-arrow-up-right" aria-hidden="true"><path d="M7 7h10v10"></path>'
         '<path d="M7 17 17 7"></path></svg>')


def fetch_releases():
    """Published releases, newest first. RELEASES_JSON reads a saved reply instead."""
    saved = os.environ.get("RELEASES_JSON")
    if saved:
        data = json.loads(pathlib.Path(saved).read_text(encoding="utf-8"))
    else:
        headers = {"Accept": "application/vnd.github+json", "User-Agent": "pacecrest-website"}
        if os.environ.get("GITHUB_TOKEN"):
            headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
        with urllib.request.urlopen(urllib.request.Request(API, headers=headers), timeout=30) as reply:
            data = json.load(reply)
    found = [r for r in data if not r.get("draft") and not r.get("prerelease")]
    return sorted(found, key=lambda r: r["published_at"], reverse=True)


def latest_details(releases):
    """What the download section shows."""
    if not releases:
        sys.exit("no published release")
    release = releases[0]
    exe = next((a for a in release["assets"] if a["name"] == INSTALLER), None)
    if not exe:
        sys.exit(f"{release['tag_name']} has no {INSTALLER}; the download link would break")
    digest = (exe.get("digest") or "").removeprefix("sha256:")
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        sys.exit(f"GitHub gives no SHA-256 for {INSTALLER} yet")
    return {"tag": release["tag_name"], "version": release["tag_name"].lstrip("v"),
            "published": release["published_at"], "file": INSTALLER, "bytes": exe["size"],
            "sha256": digest, "signed": False}


def plain(text):
    """Markdown to plain text, for one line."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return re.sub(r"\*\*|__|`", "", text).replace(" > ", " › ").strip()


def parse_notes(release):
    """Turn a release body with **headings** and bullets into title and lists."""
    title, group, out = "", "added", {}
    for line in (release.get("body") or "").splitlines():
        line = line.strip()
        head = re.fullmatch(r"(?:#{1,4}\s+(.+)|\*\*([^*]+)\*\*:?)", line)
        if head:
            name = plain(head.group(1) or head.group(2))
            title = title or name
            low = name.lower()
            group = ("fixed" if "fix" in low else
                     "improved" if re.search(r"better|improv|quicker|faster", low) else "added")
        elif re.match(r"[-*+]\s+", line):
            out.setdefault(group, []).append(plain(line[2:]))
    out = {k: list(dict.fromkeys(v))[:6] for k, v in out.items()}
    return {"title": title or plain(release.get("name") or release["tag_name"]), **out}


def timeline(releases):
    """Hand-written notes from releases.json win; others come from the release body."""
    written = json.loads((ROOT / "releases.json").read_text(encoding="utf-8"))
    return [{"tag": r["tag_name"], "published": r["published_at"],
             **(written.get(r["tag_name"]) or parse_notes(r))} for r in releases[:MAX_ENTRIES]]


def date_tag(iso):
    day = datetime.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return f'<time dateTime="{iso}">{day:%B} {day.day}, {day.year}</time>'


def facts_html(latest):
    return (f'<div><dt>Version</dt><dd>{htmllib.escape(latest["version"])}</dd></div>'
            f'<div><dt>Released</dt><dd>{date_tag(latest["published"])}</dd></div>'
            f'<div><dt>Size</dt><dd>{latest["bytes"] / 1e6:.1f}<!-- --> MB</dd></div>')


def timeline_html(entries):
    """The same markup the page's script renders."""
    out = []
    for n, entry in enumerate(entries):
        version = htmllib.escape(entry["tag"][1:])
        groups = "".join(
            f'<div class="change"><small>{label}</small><ul>'
            + "".join(f"<li>{htmllib.escape(item)}</li>" for item in entry[key]) + "</ul></div>"
            for label, key in (("New", "added"), ("Better", "improved"), ("Fixed", "fixed")) if entry.get(key))
        first = ' data-first="true"' if n == 0 else ""
        out.append(f'<article{first}><header><strong>{version}</strong>{date_tag(entry["published"])}</header>'
                   f'<div><h3>{htmllib.escape(entry["title"])}</h3>{groups}'
                   f'<a href="https://github.com/{REPO}/releases/tag/{htmllib.escape(entry["tag"])}" rel="noopener">'
                   f'Full notes for <!-- -->{version}{ARROW}</a></div></article>')
    return "".join(out)


def js_literal(value):
    return json.dumps(value, ensure_ascii=False).replace("<", "\\u003c")


def fill(page, values):
    for mark, value in values.items():
        if page.count(mark) != 1:
            sys.exit(f"expected one {mark} in the page")
        page = page.replace(mark, value)
    return page


def asset(data, name, ext):
    """Write data under a content-hashed name and return that name."""
    out = f"{name}.{hashlib.sha256(data).hexdigest()[:10]}.{ext}"
    (DIST / "assets" / out).write_bytes(data)
    return out


def main():
    releases = fetch_releases()
    latest, entries = latest_details(releases), timeline(releases)

    shutil.rmtree(DIST, ignore_errors=True)
    shutil.copytree(SRC, DIST, ignore=shutil.ignore_patterns("index.html", "polish.css", "contact.html", "contact.css"))
    (DIST / "assets").mkdir()
    html = fill((SRC / "index.html").read_text(encoding="utf-8"), {
        "__PC_LATEST__": js_literal(latest), "__PC_RELEASES__": js_literal(entries),
        "<!--pc:facts-->": facts_html(latest), "<!--pc:sha-->": latest["sha256"],
        "<!--pc:timeline-->": timeline_html(entries)})

    style = re.search(r"<style\b[^>]*>(.*?)</style>", html, re.S)
    css = style.group(1) + (SRC / "polish.css").read_text(encoding="utf-8")
    css = re.sub(r"url\((['\"]?)data:font/woff2;base64,([A-Za-z0-9+/=]+)\1\)",
                 lambda m: f"url(./{asset(base64.b64decode(m.group(2)), 'font', 'woff2')})", css)
    css = css.replace("url(./img/", "url(../img/").replace('url("./img/', 'url("../img/')
    css_name = asset(css.encode(), "app", "css")
    html = html[:style.start()] + f'<link rel="stylesheet" href="./assets/{css_name}">' + html[style.end():]

    script = re.search(r'<script type="module"[^>]*>(.*?)</script>', html, re.S)
    js_name = asset(script.group(1).encode(), "app", "js")
    loader = ("(()=>{let done;const go=()=>{if(done)return;done=1;const s=document.createElement('script');"
              f"s.type='module';s.src='./assets/{js_name}';document.body.append(s)}};"
              "['pointerdown','keydown','touchstart','scroll'].forEach(e=>addEventListener(e,go,{once:true,passive:true}));"
              "addEventListener('load',()=>setTimeout(go,1200))})()")
    loader_name = asset(loader.encode(), "load", "js")
    html = html[:script.start()] + html[script.end():]

    head = (f'<link rel="canonical" href="{SITE}">'
            '<link rel="icon" type="image/webp" href="./img/logo-dark.webp">'
            f'<meta property="og:url" content="{SITE}">'
            f'<meta property="og:image" content="{SITE}img/social.jpg">'
            '<noscript><style>[style*="opacity:0"]{opacity:1!important;transform:none!important}</style></noscript>')
    html = html.replace("</head>", head + "</head>", 1)
    html = html.replace("</body>", f'<script src="./assets/{loader_name}" defer></script><script src="./sound.js" defer></script></body>', 1)
    (DIST / "index.html").write_text(html, encoding="utf-8")

    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    site_key = os.environ.get("TURNSTILE_SITE_KEY") or config["turnstileSiteKey"]
    if not site_key:
        print("WARNING: no Turnstile site key, the contact form will stay closed")
    contact_css = asset((SRC / "contact.css").read_bytes(), "contact", "css")
    contact = fill((SRC / "contact.html").read_text(encoding="utf-8"),
                   {"__APP_CSS__": css_name, "__CONTACT_CSS__": contact_css})
    (DIST / "contact.html").write_text(contact.replace("__SITE_KEY__", htmllib.escape(site_key)), encoding="utf-8")

    (DIST / "release.json").write_text(json.dumps(latest) + "\n", encoding="utf-8")
    (DIST / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE}sitemap.xml\n")
    (DIST / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        f"<url><loc>{SITE}</loc></url><url><loc>{SITE}contact</loc></url></urlset>\n")
    (DIST / "404.html").write_text('<!doctype html><html lang="en"><meta charset="utf-8"><title>Not found · Pacecrest</title>'
                                   '<p>This page does not exist. <a href="/">Go to Pacecrest</a></p>')
    turnstile = "https://challenges.cloudflare.com"
    (DIST / "_headers").write_text(
        "/*\n  X-Content-Type-Options: nosniff\n  Referrer-Policy: strict-origin-when-cross-origin\n"
        "  X-Frame-Options: DENY\n  Permissions-Policy: camera=(), microphone=(), geolocation=()\n"
        f"  Content-Security-Policy: default-src 'self'; script-src 'self' {turnstile}; frame-src {turnstile}; "
        "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; "
        "media-src 'self' blob:; connect-src 'self'; form-action 'self'; object-src 'none'; "
        "base-uri 'self'; frame-ancestors 'none'\n\n/assets/*\n  Cache-Control: public, max-age=31536000, immutable\n")
    print(f"built {DIST} for {latest['tag']}")


if __name__ == "__main__":
    main()
