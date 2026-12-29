"""Talks to the AI service the person connected, with their own key or on their own PC.

Every service here understands the same chat format. Nothing is sent before the person
connects one, and then only what they ask, translate or choose to send. The key is stored
encrypted for this Windows user. Conversations stay in memory.
"""
import json
import re
import threading
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from PySide6.QtCore import QIODevice, QObject, QSaveFile, Signal

LONGEST = 200_000       # characters kept of one answer
OTHER_USES = re.compile(r"image|audio|tts|live|realtime|transcri|embed|search|instruct|codex|cyber|robot|native|"
                        r"computer|moderation|aqa|veo|imagen|lyria|translate", re.I)


@dataclass(frozen=True)
class Service:
    """Where a service lives and what a person needs to know about it."""
    name: str
    base: str
    keys: str           # page that hands out keys, or empty when none is needed
    note: str


SERVICES = {
    "gemini": Service("Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai",
                      "https://aistudio.google.com/apikey",
                      "Has a free tier. Google may use what you send on the free tier to improve its products, "
                      "so leave out private text."),
    "openai": Service("OpenAI", "https://api.openai.com/v1", "https://platform.openai.com/api-keys",
                      "Paid by use, billed by OpenAI. A ChatGPT subscription is separate from this."),
    "ollama": Service("Ollama on this PC", "http://127.0.0.1:11434/v1", "",
                      "Free and private: nothing leaves your computer. Install Ollama and download a model first."),
}


class Stay(HTTPRedirectHandler):
    """Never follow a redirect: the key must reach no other address."""

    def redirect_request(self, *_):
        return None


class Trouble(Exception):
    """Something to tell the person, in their words."""


def call(service, path, key, body=None, timeout=60):
    """Open a request. @param body sent as JSON, or None to only read."""
    headers = {"Content-Type": "application/json", "User-Agent": "Pacecrest"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    data = json.dumps(body).encode() if body is not None else None
    local = [ProxyHandler({})] if not service.keys else []
    try:
        return build_opener(Stay, *local).open(Request(service.base + path, data, headers), timeout=timeout)
    except HTTPError as error:
        raise Trouble(explain(service, error)) from None
    except (URLError, OSError):
        raise Trouble("Ollama is not running on this PC" if not service.keys
                      else f"{service.name} did not answer. Check your internet connection.") from None


def explain(service, error):
    """Turn an HTTP error into a sentence. The reply itself may be technical or repeat the key."""
    try:
        reply = error.read(4000).decode("utf-8", "replace").lower()
    except OSError:
        reply = ""
    finally:
        error.close()
    if error.code in (401, 403) or (error.code == 400 and "api key" in reply):
        return f"{service.name} did not accept the key"
    if error.code == 429:
        return f"{service.name} says your limit is reached. Wait a little, or choose another model."
    if error.code == 404:
        return "This model is not available. Choose another one."
    if error.code >= 500:
        return f"{service.name} is busy. Try again in a moment."
    return f"{service.name} refused the request ({error.code}). Another model may work."


def version(name):
    """Sort key: gemini-3.10-flash comes after gemini-3.9-flash."""
    return [int(part) for part in re.findall(r"\d+", name)[:2]]


def usable(kind, names):
    """Models that chat, the suggested one first."""
    names = [name.removeprefix("models/") for name in names]
    if kind == "ollama":
        return [name for name in names if "embed" not in name]
    start = ("gemini", "gemma") if kind == "gemini" else ("gpt", "chat")
    names = sorted({n for n in names if n.startswith(start) and not OTHER_USES.search(n)}, key=lambda n: (version(n), n),
                   reverse=True)
    if kind == "gemini":
        good = [n for n in names if re.fullmatch(r"gemini-[\d.]+-flash", n)]
    else:
        good = [n for n in names if n == "chat-latest"]
    return good[:1] + [n for n in names if n not in good[:1]]


def models(kind, key):
    """Ask which models this key may use. This also proves that the key works."""
    with call(SERVICES[kind], "/models", key, timeout=20) as reply:
        rows = json.loads(reply.read(4 * 1024**2)).get("data") or []
    found = usable(kind, [str(row["id"]) for row in rows if isinstance(row, dict) and row.get("id")])
    if not found:
        raise Trouble("No models yet. Download one in Ollama first." if kind == "ollama"
                      else "This key has no model that can chat")
    return found


def pieces(lines):
    """Read a streamed reply. @return the text parts as they arrive."""
    for line in lines:
        line = line.decode("utf-8", "replace").strip()
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            return
        try:
            row = json.loads(data)
        except ValueError:
            continue
        for choice in row.get("choices") or []:
            text = (choice.get("delta") or {}).get("content")
            if text:
                yield text


class Assistant(QObject):
    """The connection, the chosen model, and requests in the background."""
    changed = Signal()                  # connected, disconnected or another model
    checked = Signal(str, str, object, str)     # service, key, models, trouble
    part = Signal(int, str)             # request, more text
    ended = Signal(int, str)            # request, trouble or ""
    failed = Signal(str)

    def __init__(self, path=None, protect=None, parent=None):
        super().__init__(parent)
        self.path, self.protect = path, protect
        self.kind, self.key, self.model, self.models = "", "", "", []
        self.checking = False
        self.count = 0
        self.stopped = set()
        self.checked.connect(self.take)
        if path and path.exists():
            try:
                data = json.loads(protect(path.read_bytes(), True))
                if data["kind"] in SERVICES:
                    self.kind, self.key, self.model = data["kind"], data["key"], data["model"]
                    self.models = [str(name) for name in data["models"]]
            except (OSError, ValueError, TypeError, KeyError):
                self.kind = ""

    @property
    def ready(self):
        return bool(self.kind and self.model)

    def save(self):
        self.changed.emit()
        if not self.path:
            return
        try:
            if not self.kind:
                self.path.unlink(missing_ok=True)
                return
            self.path.parent.mkdir(parents=True, exist_ok=True)
            raw = self.protect(json.dumps(dict(kind=self.kind, key=self.key, model=self.model,
                                               models=self.models)).encode())
            out = QSaveFile(str(self.path))
            if not out.open(QIODevice.WriteOnly) or out.write(raw) != len(raw) or not out.commit():
                raise OSError("disk error")
        except OSError as error:
            self.failed.emit(f"AI settings not saved: {error}")

    def connect_to(self, kind, key):
        """Try a service. The answer comes with checked."""
        key = key.strip()
        if self.checking:
            return
        if SERVICES[kind].keys and not re.fullmatch(r"[\x21-\x7e]{8,400}", key):
            self.checked.emit(kind, "", None, "Paste your key first")
            return
        self.checking = True

        def run():
            try:
                found, trouble = models(kind, key), ""
            except Trouble as error:
                found, trouble = None, str(error)
            except Exception:           # Replies come from outside.
                found, trouble = None, "The reply could not be read. Try again."
            self.tell(self.checked, kind, key, found, trouble)
        threading.Thread(target=run, daemon=True).start()

    def take(self, kind, key, found, trouble):
        self.checking = False
        if found:
            self.kind, self.key, self.models, self.model = kind, key, found, found[0]
            self.save()

    def choose(self, model):
        if model in self.models and model != self.model:
            self.model = model
            self.save()

    def disconnect_service(self):
        """Forget the key."""
        self.stopped.update(range(1, self.count + 1))
        self.kind = self.key = self.model = ""
        self.models = []
        self.save()

    @staticmethod
    def tell(signal, *values):
        try:
            signal.emit(*values)
        except RuntimeError:
            pass                        # Pacecrest is closing.

    def ask(self, messages):
        """Send a conversation. @return the number that part and ended carry."""
        self.count += 1
        number, kind, key = self.count, self.kind, self.key
        body = dict(model=self.model, messages=messages, stream=True)

        def run():
            trouble, long = "", 0
            try:
                with call(SERVICES[kind], "/chat/completions", key, body, 120) as reply:
                    for text in pieces(reply):
                        if number in self.stopped or long > LONGEST:
                            break
                        long += len(text)
                        self.tell(self.part, number, text)
                if not long and number not in self.stopped:
                    trouble = "The model gave no answer. Try other words or another model."
            except Trouble as error:
                trouble = str(error)
            except Exception:
                trouble = "The connection broke off. Try again."
            self.tell(self.ended, number, "" if number in self.stopped else trouble)
        threading.Thread(target=run, daemon=True).start()
        return number

    def stop(self, number):
        """Keep what has arrived and ignore the rest."""
        self.stopped.add(number)
