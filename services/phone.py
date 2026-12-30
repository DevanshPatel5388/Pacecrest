"""Sends files and text between this PC and a phone on the same Wi-Fi.

The phone needs no app. It opens a small page that this PC serves while the link is on.
Nothing goes over the internet. The address holds a long random key that is new each time,
and the first device that opens it is the only one that may use it. The page is not
encrypted, because phones refuse certificates that a PC makes for itself, so the person is
told to use a Wi-Fi they trust.
"""
import http.client
import ipaddress
import json
import re
import secrets
import shutil
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

from PySide6.QtCore import QObject, QStandardPaths, QTimer, Signal
from PySide6.QtNetwork import QAbstractSocket, QNetworkInterface

from services.convert import free_name

PORT = 47615            # the same each time where possible, so a firewall rule keeps working
IDLE = 15 * 60          # seconds without the phone until the link ends by itself
HERE = 8                # seconds after its last sign that the phone still counts as connected
TEXT = 200_000          # characters of one text
SPARE = 500 * 1024 ** 2         # bytes that stay free on the disk
CHUNK = 256 * 1024
VIRTUAL = re.compile(r"virtual|vethernet|vmware|hyper-v|wsl|docker|tailscale|zerotier|vpn|wireguard|tap|tun|bluetooth", re.I)
RISKY = {".exe", ".msi", ".bat", ".cmd", ".com", ".scr", ".ps1", ".vbs", ".js", ".jar", ".lnk", ".reg", ".hta", ".url", ".appx",
         ".msix", ".iso", ".docm", ".xlsm"}
NAMES = {"CON", "PRN", "AUX", "NUL", *(f"{port}{n}" for port in ("COM", "LPT") for n in range(1, 10))}
PAGE = Path(__file__).resolve().parent.parent / "assets" / "phone.html"


def way_out():
    """@return the address this PC uses to reach other networks. Nothing is sent to find out."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))
            return probe.getsockname()[0]
        except OSError:
            return ""


def order(places, out):
    """Put the network that a phone at home shares first.

    A PC can have several, such as its own hotspot, a VPN, or those of virtual machines. The one
    that leads to the router is right.
    @param places (address, name, whether it is virtual, whether it is Wi-Fi) of each network.
    """
    return sorted(places, key=lambda place: (place[2], place[0] != out, not place[3], place[0]))


def networks():
    """@return (address, name) of this PC in each of its networks, the most likely one first."""
    found = []
    for place in QNetworkInterface.allInterfaces():
        flags, name = place.flags(), place.humanReadableName()
        if not (flags & QNetworkInterface.IsUp and flags & QNetworkInterface.IsRunning) or flags & QNetworkInterface.IsLoopBack:
            continue
        for entry in place.addressEntries():
            address = entry.ip()
            if address.protocol() == QAbstractSocket.IPv4Protocol:
                text = address.toString()
                where = ipaddress.ip_address(text)
                if where.is_private and not where.is_link_local:
                    found.append((text, name, bool(VIRTUAL.search(name)) or place.type() == QNetworkInterface.Virtual,
                                  place.type() == QNetworkInterface.Wifi))
    return [(address, name) for address, name, *_ in order(found, way_out())]


def folder():
    """Where files from the phone go."""
    return Path(QStandardPaths.writableLocation(QStandardPaths.DownloadLocation)) / "From phone"


def safe_name(name):
    """Make a file name from the phone fit for Windows, without any folder in it."""
    name = re.split(r"[\\/]", name)[-1]
    name = re.sub(r'[\x00-\x1f<>:"|?*\u202a-\u202e\u2066-\u2069]', "_", name).strip(" .")
    stem, dot, suffix = name.rpartition(".")
    if not dot or len(suffix) > 12:
        stem, suffix = name, ""
    stem = stem[:120].strip(" .") or "File"
    if stem.split(".")[0].upper() in NAMES:
        stem = "_" + stem
    return stem + (f".{suffix}" if suffix else "")


def device_of(agent):
    """@return what to call the phone, from what its browser says."""
    for mark, name in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android phone"), ("Macintosh", "Mac or iPad")):
        if mark in agent:
            return name
    return "Your device"


class Door(ThreadingHTTPServer):
    """The server. allow_reuse_address would let another Windows program take over the port."""
    daemon_threads = True
    allow_reuse_address = sys.platform != "win32"

    def __init__(self, where, link):
        self.link = link
        super().__init__(where, Guest)

    def verify_request(self, request, client_address):
        self.link.knock(client_address[0])
        return True

    def handle_error(self, request, client_address):
        pass                    # A phone that leaves in the middle is ordinary.


class Guest(BaseHTTPRequestHandler):
    """One request of the phone."""
    protocol_version = "HTTP/1.1"
    timeout = 40
    server_version, sys_version = "Pacecrest", ""

    def log_message(self, *_):
        pass

    def reply(self, code, data=b"", kind="application/json", more=()):
        self.send_response(code)
        for name, value in (("Content-Type", kind), ("Content-Length", str(len(data))), ("Cache-Control", "no-store"),
                            ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"), *more):
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def refuse(self, code, text=""):
        """End the connection too, because the rest of the request was not read."""
        self.close_connection = True
        self.reply(code, json.dumps(dict(trouble=text)).encode(), more=(("Connection", "close"),))
        # Hanging up while something is still coming in can destroy the answer on its way. So say that
        # nothing more follows, and let a little of the rest arrive.
        try:
            self.wfile.flush()
            self.connection.shutdown(socket.SHUT_WR)
            self.connection.settimeout(1)
            until, left = time.monotonic() + 2, 8 * 1024 ** 2
            while left > 0 and time.monotonic() < until:
                data = self.connection.recv(CHUNK)
                if not data:
                    break
                left -= len(data)
        except OSError:
            pass

    def path_of(self):
        """@return the parts after the key, or None when this visitor may not come in."""
        parts = urlsplit(self.path).path.split("/")
        link = self.server.link
        if len(parts) < 3 or not secrets.compare_digest(parts[1].encode(), link.token.encode()):
            self.refuse(404)
            return None
        if not link.welcome(self.client_address[0], self.headers.get("User-Agent", "")):
            self.refuse(403, "Another device uses this link. Start a new one on your PC.")
            return None
        return parts[2:]

    def do_GET(self):
        parts = self.path_of()
        if parts is None:
            return
        link = self.server.link
        if parts == [""]:
            rule = "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; img-src data:"
            self.reply(200, PAGE.read_bytes(), "text/html; charset=utf-8",
                       (("Content-Security-Policy", rule), ("X-Frame-Options", "DENY")))
        elif parts == ["state"]:
            self.reply(200, json.dumps(link.state()).encode())
        elif parts[0] == "file" and len(parts) == 3:
            self.give(link.offered(parts[1]))
        else:
            self.refuse(404)

    do_HEAD = do_GET

    def give(self, path):
        """Send a file, or the part of it that the phone asks for."""
        try:
            size = path.stat().st_size if path else -1
            source = open(path, "rb") if size >= 0 else None
        except OSError:
            source = None
        if source is None:
            self.refuse(404, "This file is no longer there")
            return
        with source:
            start, end, code = 0, size - 1, 200
            asked = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
            if asked and int(asked[1]) < size:
                start, end, code = int(asked[1]), min(size - 1, int(asked[2] or size - 1)), 206
            self.send_response(code)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(max(0, end - start + 1)))
            self.send_header("Accept-Ranges", "bytes")
            if code == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(path.name, safe='')}")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            if self.command == "HEAD":
                return
            source.seek(start)
            left = end - start + 1
            while left > 0 and self.server.link.on:
                data = source.read(min(CHUNK, left))
                if not data:
                    break
                self.wfile.write(data)
                left -= len(data)
                self.server.link.touch()
            if left > 0:
                self.close_connection = True

    def do_POST(self):
        parts = self.path_of()
        if parts is None:
            return
        length = self.headers.get("Content-Length", "")
        if not length.isdigit():
            self.refuse(411, "This browser did not say how large the file is")
        elif parts == ["text"]:
            if int(length) > TEXT * 4:
                self.refuse(413, "This text is too long")
                return
            text = self.rfile.read(int(length)).decode("utf-8", "replace")[:TEXT]
            if text.strip():
                self.server.link.tell(self.server.link.text_came, text)
            self.reply(200, b"{}")
        elif parts == ["upload"]:
            name = (parse_qs(urlsplit(self.path).query).get("name") or [""])[0]
            self.take(name, int(length))
        else:
            self.refuse(404)

    def take(self, name, size):
        """Write a file from the phone to the disk as it arrives."""
        link = self.server.link
        try:
            link.folder.mkdir(parents=True, exist_ok=True)
            if shutil.disk_usage(link.folder).free < size + SPARE:
                self.refuse(507, "Your PC has too little free space")
                return
            part = link.folder / f"{secrets.token_hex(8)}.part"
            left = size
            try:
                with open(part, "wb") as out:
                    while left > 0 and link.on:
                        data = self.rfile.read(min(CHUNK, left))
                        if not data:
                            break
                        out.write(data)
                        left -= len(data)
                        link.touch()
                if left > 0:
                    self.close_connection = True
                    return
                with link.lock:         # Two files with one name may end at the same moment.
                    clean = Path(safe_name(name))
                    target = free_name(link.folder, clean.stem, clean.suffix)
                    part.rename(target)
            finally:
                part.unlink(missing_ok=True)
        except OSError:
            self.refuse(500, "Your PC could not save this file")
            return
        if sys.platform == "win32" and target.suffix.lower() in RISKY:
            try:                        # Windows then asks before it runs a program from elsewhere.
                with open(f"{target}:Zone.Identifier", "w", encoding="ascii") as mark:
                    mark.write("[ZoneTransfer]\r\nZoneId=3\r\n")
            except OSError:
                pass
        link.tell(link.file_came, str(target))
        self.reply(200, json.dumps(dict(name=target.name)).encode())


class PhoneLink(QObject):
    """The link as the rest of Pacecrest sees it. Signals arrive in the main thread."""
    changed = Signal()                  # started, stopped, connected or away
    file_came = Signal(str)
    text_came = Signal(str)
    seen = Signal()
    news = Signal()                     # the self-test ended, or a device knocked

    def __init__(self, parent=None, folder=folder):
        super().__init__(parent)
        self.where = folder
        self.folder = None
        self.server = None
        self.token, self.address = "", ""
        self.guest, self.device = "", ""
        self.last = 0.0                 # when the phone was heard last
        self.on = self.here = False
        self.answers = None             # whether this PC can open its own page, None until that is known
        self.knocked = False            # whether any other device has reached this PC
        self.closing = None
        self.files = {}                 # id: path of the files offered to the phone
        self.text = ""                  # text offered to the phone
        self.lock = threading.Lock()
        self.watch = QTimer(self)
        self.watch.setInterval(1500)
        self.watch.timeout.connect(self.look)
        self.seen.connect(self.look)

    @staticmethod
    def tell(signal, *values):
        try:
            signal.emit(*values)
        except RuntimeError:
            pass                        # Pacecrest is closing.

    @property
    def url(self):
        return f"http://{self.address}:{self.server.server_port}/{self.token}/" if self.server else ""

    def start(self, address=""):
        """Open the door. @param address one of networks(). @return False when there is no network."""
        self.stop()
        address = address or next((address for address, _ in networks()), "")
        if not address:
            return False
        self.folder = self.where()
        if self.closing:
            self.closing.join(2)        # The usual port is free again then.
        for port in (PORT, 0):
            try:
                self.server = Door((address, port), self)
                break
            except OSError:
                self.server = None
        if not self.server:
            return False
        self.token, self.address = secrets.token_urlsafe(16), address
        self.guest = self.device = ""
        self.on, self.here, self.last = True, False, time.monotonic()
        self.answers, self.knocked = None, False
        threading.Thread(target=self.server.serve_forever, kwargs=dict(poll_interval=.2), daemon=True).start()
        threading.Thread(target=self.try_out, args=(self.server,), daemon=True).start()
        self.watch.start()
        self.changed.emit()
        return True

    def try_out(self, server):
        """Knock on the own door, to tell a fault of this PC from one of the network."""
        line = http.client.HTTPConnection(*server.server_address[:2], timeout=6)
        try:
            line.request("GET", "/")
            good = line.getresponse().status == 404
        except (OSError, http.client.HTTPException):
            good = False
        finally:
            line.close()
        if server is self.server:
            self.answers = good
            self.tell(self.news)

    def stop(self):
        """Close the door. The address never works again."""
        server, self.server = self.server, None
        self.on = self.here = False
        self.watch.stop()
        if server:
            self.token = secrets.token_urlsafe(16)
            self.files, self.text = {}, ""

            def close():
                server.shutdown()
                server.server_close()
            self.closing = threading.Thread(target=close, daemon=True)
            self.closing.start()
            self.changed.emit()

    def look(self):
        """Notice that the phone came or left, and end a link nobody uses."""
        away = time.monotonic() - self.last
        here = bool(self.guest) and away < HERE
        if self.on and away > IDLE:
            self.stop()
        elif self.on and not self.guest and not self.address.startswith("127.") and self.address not in dict(networks()):
            self.start()                # The PC moved to another network, such as the hotspot of the phone.
        elif here != self.here:
            self.here = here
            self.changed.emit()

    # Called by the server's threads

    def knock(self, address):
        """Some device opened a connection, with the right code or not."""
        if address != self.address and not self.knocked:
            self.knocked = True
            self.tell(self.news)

    def welcome(self, address, agent):
        """Let the first device in, and nobody else."""
        with self.lock:
            if not self.on:
                return False
            if not self.guest:
                self.guest, self.device = address, device_of(agent)
            if address != self.guest:
                return False
        fresh = time.monotonic() - self.last > HERE or not self.here
        self.touch()
        if fresh:
            self.tell(self.seen)
        return True

    def touch(self):
        self.last = time.monotonic()

    def state(self):
        """What the page shows."""
        rows = []
        for key, path in list(self.files.items()):
            try:
                rows.append(dict(id=key, name=path.name, size=path.stat().st_size))
            except OSError:
                pass
        return dict(files=rows, text=self.text)

    def offered(self, key):
        return self.files.get(key)

    # Offers of this PC

    def offer(self, paths):
        """Let the phone download these files. @return how many are new."""
        there, count = set(self.files.values()), 0
        for path in map(Path, paths):
            if path.is_file() and path not in there:
                self.files = {**self.files, secrets.token_hex(6): path}
                there.add(path)
                count += 1
        if count:
            self.changed.emit()
        return count

    def withdraw(self, path):
        self.files = {key: other for key, other in self.files.items() if other != Path(path)}
        self.changed.emit()

    def offer_text(self, text):
        self.text = text[:TEXT]
        self.changed.emit()
