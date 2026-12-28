"""The sites on Home. Each one opens in the default browser."""
import base64
import json
import re
import threading
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

from PySide6.QtCore import QBuffer, QIODevice, QObject, QSaveFile, QSize, Qt, Signal
from PySide6.QtGui import QImageReader

MOST = 8
ICON = 96               # pixels
LARGEST = 1024 * 1024   # bytes read for one page or icon


@dataclass
class Site:
    url: str
    name: str
    icon: str = ""      # PNG as base64, empty while there is none


def clean(text):
    """Turn typed text into a web address. @return "" if it cannot be one."""
    text = text.strip()
    if not text or re.search(r"\s", text):
        return ""
    if "://" not in text:
        text = "https://" + text
    try:
        parts = urlsplit(text)
        host = parts.hostname or ""
        parts.port  # Raises for a port that is not a number.
    except ValueError:
        return ""
    good = parts.scheme.lower() in ("http", "https") and not parts.username and (
        host == "localhost" or re.fullmatch(r"[\w-]+(\.[\w-]+)+", host))
    return text if good else ""


def name_for(url):
    """A short name: youtube.com is Youtube, docs.google.com is Docs."""
    return (urlsplit(url).hostname or "").removeprefix("www.").split(".")[0].capitalize()


class Links(HTMLParser):
    """Collects the icons a page declares as (size, address)."""

    def __init__(self):
        super().__init__()
        self.found = []

    def handle_starttag(self, tag, attrs):
        values = {key: value or "" for key, value in attrs}
        kinds = values.get("rel", "").lower().split()
        if tag != "link" or not values.get("href") or not {"icon", "apple-touch-icon"} & set(kinds):
            return
        size = re.match(r"\d+", values.get("sizes", ""))
        self.found.append((int(size[0]) if size else 180 if "apple-touch-icon" in kinds else 16, values["href"]))


def fetch(url):
    """@return (final address, bytes)."""
    if urlsplit(url).scheme not in ("http", "https"):
        raise ValueError("Not a web address")
    with urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0) Pacecrest"}), timeout=8) as reply:
        return reply.geturl(), reply.read(LARGEST)


def to_png(raw):
    """Decode an untrusted picture, the largest one in an ICO. @return PNG as base64, or ""."""
    source = QBuffer()
    source.setData(raw)
    source.open(QIODevice.ReadOnly)
    reader = QImageReader(source)
    best, area = 0, 0
    for i in range(min(20, max(1, reader.imageCount()))):
        reader.jumpToImage(i)
        size = reader.size()
        if size.width() * size.height() > area:
            best, area = i, size.width() * size.height()
    if not 0 < area <= 2048 * 2048:
        return ""
    reader.jumpToImage(best)
    image = reader.read()
    if image.isNull():
        return ""
    if max(image.width(), image.height()) > ICON:
        image = image.scaled(QSize(ICON, ICON), Qt.KeepAspectRatio, Qt.SmoothTransformation)
    out = QBuffer()
    out.open(QIODevice.WriteOnly)
    image.save(out, "PNG")
    return base64.b64encode(bytes(out.data())).decode("ascii")


def find_icon(url, get=fetch):
    """Ask the site itself for its icon. No other service learns which sites are here."""
    places = []
    try:
        base, page = get(url)
        links = Links()
        links.feed(page.decode("utf-8", "replace"))
        places = [urljoin(base, href) for _, href in sorted(links.found, key=lambda row: -min(row[0], 192))]
    except (OSError, ValueError):
        base = url
    for place in [*places[:4], urljoin(base, "/favicon.ico")]:
        try:
            icon = to_png(get(place)[1])
        except (OSError, ValueError):
            continue
        if icon:
            return icon
    return ""


class Launch(QObject):
    """Keeps up to eight sites, encrypted for this Windows user."""
    changed = Signal()
    failed = Signal(str)
    found = Signal(str, str)    # address, icon

    def __init__(self, path=None, protect=None, parent=None):
        super().__init__(parent)
        self.path, self.protect = path, protect
        self.sites = []
        self.found.connect(self.set_icon)
        if path and path.exists():
            try:
                self.sites = [Site(**row) for row in json.loads(protect(path.read_bytes(), True))][:MOST]
            except (OSError, ValueError, TypeError):
                try:  # Keep the unreadable file instead of writing over it.
                    path.replace(path.with_suffix(".unreadable"))
                except OSError:
                    self.path = None

    def save(self):
        self.changed.emit()
        if not self.path:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            raw = self.protect(json.dumps([asdict(site) for site in self.sites]).encode())
            out = QSaveFile(str(self.path))
            if not out.open(QIODevice.WriteOnly) or out.write(raw) != len(raw) or not out.commit():
                raise OSError("disk error")
        except OSError as error:
            self.failed.emit(f"Sites not saved: {error}")

    def add(self, text, name=""):
        """@return "" when added, else what is wrong."""
        url = clean(text)
        if not url:
            return "Type a site such as example.com"
        if len(self.sites) >= MOST:
            return f"{MOST} sites is the most. Remove one first."
        if any(site.url == url for site in self.sites):
            return "This site is already here"
        self.sites.append(Site(url, name.strip()[:30] or name_for(url)))
        self.save()
        self.look_for_icon(url)
        return ""

    def remove(self, url):
        self.sites = [site for site in self.sites if site.url != url]
        self.save()

    def earlier(self, url):
        """Move a site one place to the front."""
        at = next((i for i, site in enumerate(self.sites) if site.url == url), 0)
        if at:
            self.sites.insert(at - 1, self.sites.pop(at))
            self.save()

    def look_for_icon(self, url):
        def run():
            try:
                self.found.emit(url, find_icon(url))
            except Exception:  # Pages come from outside, and Pacecrest may be closing. The letter stays.
                pass
        threading.Thread(target=run, daemon=True).start()

    def set_icon(self, url, icon):
        for site in self.sites:
            if site.url == url and icon:
                site.icon = icon
                self.save()
