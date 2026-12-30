#!/usr/bin/env python3
"""Build website/src into website/dist for Cloudflare Pages (standard library only)."""
import base64, hashlib, json, pathlib, re, shutil, urllib.request

ROOT = pathlib.Path(__file__).parent
SRC, DIST = ROOT / "src", ROOT / "dist"
SITE = "https://pacecrest.pages.dev/"
API = "https://api.github.com/repos/DevanshPatel5388/Pacecrest/releases/latest"


def asset(data, name, ext):
    """Write data under a content-hashed name and return that name."""
    out = f"{name}.{hashlib.sha256(data).hexdigest()[:10]}.{ext}"
    (DIST / "assets" / out).write_bytes(data)
    return out


def check_release(html):
    """Warn when the page no longer matches the latest GitHub release."""
    try:
        with urllib.request.urlopen(API, timeout=15) as reply:
            release = json.load(reply)
        exe = next(a for a in release["assets"] if a["name"].endswith(".exe"))
    except Exception as error:
        print(f"release check skipped: {error}")
        return
    wanted = [release["tag_name"].lstrip("v"), exe.get("digest", "").removeprefix("sha256:")]
    for value in filter(None, wanted):
        if value not in html:
            print(f"WARNING: page is out of date, missing {value}")


def main():
    shutil.rmtree(DIST, ignore_errors=True)
    shutil.copytree(SRC, DIST, ignore=shutil.ignore_patterns("index.html", "polish.css"))
    (DIST / "assets").mkdir()
    html = (SRC / "index.html").read_text(encoding="utf-8")
    check_release(html)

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

    (DIST / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE}sitemap.xml\n")
    (DIST / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        f"<url><loc>{SITE}</loc></url></urlset>\n")
    (DIST / "404.html").write_text('<!doctype html><html lang="en"><meta charset="utf-8"><title>Not found · Pacecrest</title>'
                                   '<p>This page does not exist. <a href="/">Go to Pacecrest</a></p>')
    (DIST / "_headers").write_text(
        "/*\n  X-Content-Type-Options: nosniff\n  Referrer-Policy: strict-origin-when-cross-origin\n"
        "  X-Frame-Options: DENY\n  Permissions-Policy: camera=(), microphone=(), geolocation=()\n"
        "  Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; font-src 'self' data:; media-src 'self' blob:; object-src 'none'; "
        "base-uri 'self'; frame-ancestors 'none'\n\n/assets/*\n  Cache-Control: public, max-age=31536000, immutable\n")
    print("built", DIST)


if __name__ == "__main__":
    main()
