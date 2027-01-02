"""Talks to the AI services the person connected, with their own keys or on their own PC.

Every service here understands the same chat format. Nothing is sent before the person
connects one, and then only what they ask, translate or choose to send. When the first
service the person chose answers. Only when they turned automatic fallback on may another one step
in, and never one that costs money or, for a question meant for this PC, one that is online.
Keys are stored encrypted for this Windows user.
"""
import base64
import json
import re
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field, replace
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import ProxyHandler, Request, build_opener

from PySide6.QtCore import QIODevice, QObject, QSaveFile, QUrl, Signal
from PySide6.QtGui import QDesktopServices

from services import chatgpt, local as qwen
from services.wire import Stay, Trouble

LONGEST = 200_000       # characters kept of one answer
AGAIN = 1.2             # seconds before an overloaded model is asked once more
REST = 60               # seconds a service rests after its limit, when it does not say how long
MOST_REST = 3600
LINK_TEXT = 14_000       # characters the Claude app takes from a link
LINK_SIZE = 24_000       # bytes of a link that Windows and the Claude app handle
OTHER_USES = re.compile(r"image|audio|tts|live|realtime|transcri|embed|search|instruct|codex|cyber|robot|native|"
                        r"computer|moderation|aqa|veo|imagen|lyria|translate", re.I)
NO_CHAT = re.compile(r"embed|whisper|tts|audio|image|video|guard|moderation|ocr|transcri|orpheus|rerank|realtime|voxtral|imagine",
                     re.I)


@dataclass(frozen=True)
class Service:
    """Where a service lives and what a person needs to know about it."""
    name: str
    base: str
    keys: str           # page that hands out keys, or empty when none is needed
    note: str
    first: str = ""     # pattern of the model to suggest


SERVICES = {
    "qwen": Service("Qwen on this PC (offline)", "", "",
                    "Free, private and works without the internet. Download a model once. Nothing you ask leaves "
                    "this PC."),
    "chatgpt": Service("ChatGPT", chatgpt.RESOURCE, "",
                       "For ChatGPT Plus and Pro. You sign in on OpenAI's page, without a key. Questions then count toward "
                       "your ChatGPT plan, and you can set a limit for Pacecrest in ChatGPT."),
    "gemini": Service("Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai",
                      "https://aistudio.google.com/apikey",
                      "Has a free tier. Google may use what you send on the free tier to improve its products, "
                      "so leave out private text."),
    "groq": Service("Groq", "https://api.groq.com/openai/v1", "https://console.groq.com/keys",
                    "Has a free tier with daily limits. Fast answers from open models.",
                    r"openai/gpt-oss-120b|llama-3\.3-70b-versatile"),
    "openrouter": Service("OpenRouter", "https://openrouter.ai/api/v1", "https://openrouter.ai/settings/keys",
                          "One key for many models. Names that end in :free cost nothing but have daily limits, and "
                          "their makers may keep what you send.", r"openrouter/free|.*:free"),
    "mistral": Service("Mistral", "https://api.mistral.ai/v1", "https://console.mistral.ai/api-keys",
                       "Has a free mode with limits. In it, Mistral may use what you send to improve its models.",
                       r"mistral-small-latest|mistral-medium-latest"),
    "cerebras": Service("Cerebras", "https://api.cerebras.ai/v1", "https://cloud.cerebras.ai",
                        "Has a free tier with daily limits. Very fast answers from open models.", r"gpt-oss-120b"),
    "openai": Service("OpenAI", "https://api.openai.com/v1", "https://platform.openai.com/api-keys",
                      "Paid by use, billed by OpenAI. A ChatGPT subscription is separate from this."),
    "anthropic": Service("Claude", "https://api.anthropic.com/v1", "https://platform.claude.com/settings/keys",
                         "Paid by use, billed by Anthropic. A Claude subscription is separate from this.",
                         r"claude-sonnet.*"),
    "deepseek": Service("DeepSeek", "https://api.deepseek.com/v1", "https://platform.deepseek.com/api_keys",
                        "Paid by use, at low prices. What you send is stored in China.", r"deepseek-chat"),
    "xai": Service("xAI Grok", "https://api.x.ai/v1", "https://console.x.ai",
                   "Paid by use, billed by xAI."),
    "ollama": Service("Ollama on this PC", "http://127.0.0.1:11434/v1", "",
                      "Free and private: nothing leaves your computer. Install Ollama and download a model first."),
    "lmstudio": Service("LM Studio on this PC", "http://127.0.0.1:1234/v1", "",
                        "Free and private: nothing leaves your computer. Load a model in LM Studio and start its "
                        "server first."),
    "own": Service("Another service", "", "own",
                   "Any service that speaks the OpenAI chat format. Paste its address, such as "
                   "https://api.example.com/v1, and its key."),
}
EARS = {                                    # services that write down speech, and the models for it
    "groq": ("whisper-large-v3-turbo", "whisper-large-v3"),
    "mistral": ("voxtral-mini-transcribe-3", "voxtral-mini-latest"),
    "openai": ("gpt-4o-mini-transcribe", "whisper-1"),
    "gemini": (),                           # its chat models listen
}
HEAR = ("Write down exactly what is said in this recording, in the language that is spoken. Do not translate, answer "
        "or explain. Reply with the words only. If nobody speaks, reply with [nothing].")
PER_MODEL = ("gemini", "groq")              # each model has a limit of its own
FREE = (*PER_MODEL, "openrouter", "mistral", "cerebras")   # changing the model here costs nothing


def paid(link, model):
    """@return whether a question to this model may cost money, so that it never steps in by itself."""
    if link.kind == "openrouter":
        return not model.endswith((":free", "/free"))
    return link.kind not in FREE and link.kind not in ("qwen", "ollama", "lmstudio")


@dataclass
class Link:
    """One connected service. model is the one the person likes best there, and their order is
    the order in which they step in for each other."""
    kind: str
    key: str
    model: str
    models: list = field(default_factory=list)
    base: str = ""      # only for a service with an address of its own

    @property
    def service(self):
        about = SERVICES[self.kind]
        return replace(about, name=urlsplit(self.base).hostname or about.name, base=self.base) if self.base else about

    @property
    def id(self):
        return self.kind, self.base


def local(address):
    return urlsplit(address).hostname in ("127.0.0.1", "localhost", "::1")


def own_address(text):
    """@return a tidy address of an own service, or "" when it is not safe to send a key to."""
    text = re.sub(r"/(chat/completions|models)/?$", "", text.strip()).rstrip("/")
    try:
        parts = urlsplit(text)
        good = parts.hostname and not parts.username and not parts.query and parts.port != 0
    except ValueError:
        return ""
    return text if good and (parts.scheme == "https" or parts.scheme == "http" and local(text)) else ""


def as_form(fields, name, data):
    """Pack fields and one sound file for sending. @return (bytes, content type)."""
    mark = uuid.uuid4().hex
    parts = [f'--{mark}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()
             for key, value in fields.items()]
    parts.append(f'--{mark}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
                 "Content-Type: audio/wav\r\n\r\n".encode() + data + b"\r\n")
    return b"".join(parts) + f"--{mark}--\r\n".encode(), f"multipart/form-data; boundary={mark}"


def call(service, path, key, body=None, timeout=60, form=None):
    """Open a request. @param body sent as JSON, or None to only read. @param form sent instead, from as_form."""
    headers = {"Content-Type": "application/json", "User-Agent": "Pacecrest"}
    if key and "api.anthropic.com" in service.base and body is None:
        headers.update({"x-api-key": key, "anthropic-version": "2023-06-01"})
    elif key:
        headers["Authorization"] = f"Bearer {key}"
    data = json.dumps(body).encode() if body is not None else None
    if form:
        data, headers["Content-Type"] = form
    here = local(service.base)
    try:
        return build_opener(Stay, *([ProxyHandler({})] if here else [])).open(
            Request(service.base + path, data, headers), timeout=timeout)
    except HTTPError as error:
        if service.name == SERVICES["chatgpt"].name:
            raise chatgpt.trouble_for(chatgpt.code_of(error), error.code) from None
        raise explain(service, error) from None
    except (URLError, OSError):
        if here:
            raise Trouble(f"{service.name.removesuffix(' on this PC')} is not running on this PC", "busy") from None
        raise Trouble(f"{service.name} did not answer. Check your internet connection.", "offline") from None


def explain(service, error):
    """Turn an HTTP error into a Trouble. The reply itself may be technical or repeat the key."""
    try:
        reply = error.read(20000).decode("utf-8", "replace").lower()
    except OSError:
        reply = ""
    finally:
        error.close()
    if error.code in (401, 403) or (error.code == 400 and re.search(r"api[ _-]?key", reply)):
        return Trouble(f"{service.name} did not accept the key", "key")
    if error.code == 402:
        return Trouble(f"{service.name} says there is no credit left on your account", "limit", MOST_REST)
    if error.code == 429:
        wait = error.headers.get("Retry-After", "") if error.headers else ""
        told = re.search(r'"retrydelay":\s*"(\d+)', reply)
        daily = "perday" in reply or "per day" in reply or "insufficient_quota" in reply or "credits" in reply
        seconds = MOST_REST if daily else int(wait) if wait.isdigit() else int(told[1]) + 1 if told else REST
        return Trouble(f"{service.name} says your limit is reached", "limit", min(MOST_REST, seconds))
    if error.code in (400, 413) and "context" in reply and re.search(r"length|size|exceed|too long|window", reply):
        return Trouble(f"This conversation is too long for this model of {service.name}. Start a new chat, or "
                       "choose another model.", "long")
    if error.code == 404:
        return Trouble(f"{service.name} no longer has this model", "model")
    if error.code >= 500:
        return Trouble(f"{service.name} is overloaded right now. Your key is fine", "busy")
    return Trouble(f"{service.name} refused the request ({error.code})", "other")


def version(name):
    """Sort key: gemini-3.10-flash comes after gemini-3.9-flash."""
    return [int(part) for part in re.findall(r"\d+", name)[:2]]


def usable(kind, names):
    """Models that chat, the suggested one first."""
    names = [name.removeprefix("models/") for name in names]
    if kind not in ("gemini", "openai"):
        names = [name for name in dict.fromkeys(names) if not NO_CHAT.search(name)]
        if kind == "openrouter":
            names.sort(key=lambda n: (n != "openrouter/free", not n.endswith(":free"), n))
        for pattern in (SERVICES[kind].first.split("|") if SERVICES[kind].first else ()):
            good = next((name for name in names if re.fullmatch(pattern, name)), None)
            if good:
                return [good] + [name for name in names if name != good]
        return names
    start = ("gemini", "gemma") if kind == "gemini" else ("gpt", "chat")
    names = sorted({n for n in names if n.startswith(start) and not OTHER_USES.search(n)}, key=lambda n: (version(n), n),
                   reverse=True)
    if kind == "gemini":
        good = [n for n in names if re.fullmatch(r"gemini-[\d.]+-flash", n)]
    else:
        good = [n for n in names if n == "chat-latest"]
    return good[:1] + [n for n in names if n not in good[:1]]


def quick(link, model):
    """@return what to send along so that a cloud model thinks less and answers sooner."""
    if link.kind == "gemini" and model.startswith("gemini-") or link.kind in ("groq", "cerebras") and "gpt-oss" in model:
        return dict(reasoning_effort="low")
    return {}


def spares(link):
    """Other free models of the same service that can step in, at most two."""
    if link.kind not in FREE:
        return []
    others = [name for name in link.models if name != link.model]
    if link.kind == "gemini":
        others = [name for name in others if re.fullmatch(r"gemini-[\d.]+-flash(-lite)?", name)]
        others.sort(key=version, reverse=True)
        others.sort(key=lambda name: name.endswith("lite"))
        light = [name for name in others if name.endswith("lite")]
        return (others[:1] + light[:1] if light and others[0] != light[0] else others[:2])
    if link.kind == "openrouter":
        others = [name for name in others if name.endswith(":free")] if link.model.endswith((":free", "/free")) else []
    return others[:2]


def models(service, key, kind="own"):
    """Ask which models this key may use. This also proves that the key works."""
    if kind == "openrouter":        # Its list of models is open to everybody, so ask about the key first.
        call(service, "/key", key, timeout=20).close()
    with call(service, "/models", key, timeout=20) as reply:
        rows = json.loads(reply.read(12 * 1024**2)).get("data") or []
    rows = [row for row in rows if isinstance(row, dict) and row.get("id")
            and (row.get("capabilities") or {}).get("completion_chat", True)]
    found = usable(kind, [str(row["id"]) for row in rows])
    if not found:
        raise Trouble("No models yet. Download or load one first." if local(service.base)
                      else "This key has no model that can chat")
    return found[:400]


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
        if isinstance(row, list):
            row = row[0] if row else {}
        if not isinstance(row, dict):
            continue
        if row.get("error"):            # Some services start well and then report that they are overloaded.
            raise Trouble("The model stopped with an error", "busy")
        for choice in row.get("choices") or []:
            text = (choice.get("delta") or {}).get("content")
            if isinstance(text, list):  # Reasoning models may send parts. Only the answer counts.
                text = "".join(part.get("text", "") for part in text
                               if isinstance(part, dict) and part.get("type") == "text")
            if text:
                yield text


def claude_link(text):
    """An address that opens the Claude app with a question filled in. The person sends it there.

    @return (address, characters of text that fit).
    """
    text, room = text[:LINK_TEXT], LINK_SIZE
    for at, letter in enumerate(text):
        room -= len(quote(letter, safe="", errors="replace"))
        if room < 0:
            text = text[:at]
            break
    return "claude://claude.ai/new?q=" + quote(text, safe="", errors="replace"), len(text)


def has_claude():
    """@return whether the Claude app is installed here."""
    try:
        import winreg
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "claude"))
        return True
    except (ImportError, OSError):
        return False


class Assistant(QObject):
    """The connections, the chosen models, and requests in the background."""
    changed = Signal()                  # another connection, order or model
    checked = Signal(object, str)       # the Link that was tried, trouble or ""
    part = Signal(int, str)             # request, more text
    answered = Signal(int, str)         # request, why another AI than the first one answers
    ended = Signal(int, str)            # request, trouble or ""
    by = Signal(int, object)            # request, who answers: kind, name, model, here
    failed = Signal(str)
    tested = Signal(object, str, bool)  # id of a link, how it went, whether it is good
    renewed = Signal(object, object)    # id of a link, its models of today
    browse = Signal(str)                # an address to open, sent from the background

    def __init__(self, path=None, protect=None, parent=None, engine=None):
        super().__init__(parent)
        self.engine = engine            # Runs Qwen on this PC, or None.
        self.path, self.protect = path, protect
        self.links = []
        self.picked = None              # (kind, base, model) chosen to answer. None: the first. False: choose again.
        self.recent = []                # the last three that were chosen, as picked
        self.pass_on = False            # Automatic fallback: let another AI answer when the chosen one cannot.
        self.cloud = False              # Then another online AI may step in too.
        self.share = False              # Then it also gets the earlier messages.
        self.state = {}                 # link id: why its last request failed (key, limit or offline)
        self.asking = {}                # running request: id of the link it was sent to
        self.resting = {}               # (link id, model): time until which it is asked last
        self.checking = False
        self.count = 0
        self.stopped = set()
        self.checked.connect(self.take)
        self.renewed.connect(self.renew)
        self.browse.connect(self.open_page)
        self.writing = threading.RLock()
        self.claude = False             # Ask through the Claude app while no AI is connected.
        self.account = chatgpt.Account(keep=self.write)
        if path and path.exists():
            try:
                data = json.loads(protect(path.read_bytes(), True))
                rows = data["links"] if "links" in data else [data]     # One service until version 0.15.
                for row in rows:
                    link = Link(str(row["kind"]), str(row["key"]), str(row["model"]),
                                [str(name) for name in row["models"]], str(row.get("base", "")))
                    if link.kind == "qwen":     # Keep only what is still on the disk.
                        link.models = engine.downloaded() if engine else []
                        if not link.models:
                            continue
                        link.model = link.model if link.model in link.models else link.models[0]
                    if link.kind in SERVICES and link.model and (link.base or link.kind != "own"):
                        self.links.append(link)
                if data.get("v", 1) >= 2:       # Older files had fallback on without asking, so it starts off.
                    self.pass_on = bool(data.get("pass_on"))
                    self.cloud, self.share = bool(data.get("cloud")), bool(data.get("share"))
                    picked = data.get("picked")
                    self.picked = tuple(map(str, picked)) if picked else picked
                    self.recent = [tuple(map(str, one)) for one in data.get("recent", [])][:3]
                self.claude = bool(data.get("claude"))
                self.account = chatgpt.Account(data.get("chatgpt"), self.write)
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                self.links = []

    @property
    def ready(self):
        return bool(self.links)

    @property
    def helps(self):
        """@return whether a question can go anywhere."""
        return self.ready or self.claude

    def chosen(self):
        """@return (link, model) that the person chose, or None when they have to choose."""
        if self.picked is False or not self.links:
            return None
        if self.picked is None:
            return self.links[0], self.links[0].model
        link = next((link for link in self.links if link.id == self.picked[:2]), None)
        if not link:
            return None
        return link, self.picked[2] if self.picked[2] in link.models else link.model

    def pin(self):
        """Hold on to the choice before the list changes, so that it does not move along."""
        chosen = self.chosen() if self.picked is None else None
        if chosen:
            self.picked = (*chosen[0].id, chosen[1])

    @property
    def model(self):
        chosen = self.chosen()
        return chosen[1] if chosen else ""

    @property
    def models(self):
        chosen = self.chosen()
        return chosen[0].models if chosen else []

    @staticmethod
    def open_page(address):
        QDesktopServices.openUrl(QUrl.fromEncoded(address.encode("ascii")))

    def save(self):
        self.changed.emit()
        self.write()

    def write(self):
        """Store everything. The ChatGPT sign-in calls this from the background too."""
        with self.writing:
            self.put_down()

    def put_down(self):
        if not self.path:
            return
        try:
            if not (self.links or self.claude or self.account.data):
                self.path.unlink(missing_ok=True)
                return
            self.path.parent.mkdir(parents=True, exist_ok=True)
            raw = self.protect(json.dumps(dict(v=2, links=[asdict(link) for link in self.links],
                                               pass_on=self.pass_on, cloud=self.cloud, share=self.share,
                                               picked=self.picked, recent=self.recent, claude=self.claude,
                                               chatgpt=dict(self.account.data))).encode())
            out = QSaveFile(str(self.path))
            if not out.open(QIODevice.WriteOnly) or out.write(raw) != len(raw) or not out.commit():
                raise OSError("disk error")
        except OSError as error:
            self.tell(self.failed, f"AI settings not saved: {error}")

    def connect_to(self, kind, key, base=""):
        """Try a service. The answer comes with checked. @param base address of an own service."""
        if self.checking:
            return
        link = Link(kind, key.strip(), "", [], own_address(base) if kind == "own" else "")
        if kind == "own" and not link.base:
            self.checked.emit(link, "Paste an address that starts with https://")
            return
        if kind == "chatgpt":
            link.key = ""
        needed = SERVICES[kind].keys and not (link.base and local(link.base))
        if (needed or link.key) and not re.fullmatch(r"[\x21-\x7e]{8,400}", link.key):
            self.checked.emit(link, "Paste your key first")
            return
        self.checking = True

        def run():
            try:
                if kind == "chatgpt":
                    self.account.sign_in(lambda address: self.tell(self.browse, address))
                link.models, trouble = self.models_of(link), ""
                link.model = link.models[0]
            except Trouble as error:
                trouble = str(error)
                if self.account.signed_in and not any(other.kind == "chatgpt" for other in self.links):
                    self.account.sign_out()     # Nothing can use it, so keep no tokens.
            except Exception:           # Replies come from outside.
                trouble = "The reply could not be read. Try again."
            self.tell(self.checked, link, trouble)
        threading.Thread(target=run, daemon=True).start()

    def cancel(self):
        """Stop waiting for a sign-in in the browser."""
        self.account.cancelled.set()

    def models_of(self, link):
        """Ask which models a link may use."""
        if link.kind == "qwen":
            found = self.engine.downloaded() if self.engine else []
            if not found:
                raise Trouble("Download a Qwen model first")
            return found
        if link.kind != "chatgpt":
            return models(link.service, link.key, link.kind)
        with self.call_chatgpt("/models") as reply:
            rows = json.loads(reply.read(12 * 1024**2)).get("models") or []
        found = [str(row["slug"]) for row in rows if row.get("slug") and row.get("visibility") == "list"]
        if not found:
            raise Trouble("Your ChatGPT account has no model for other apps. This needs ChatGPT Plus or Pro.")
        return found

    def call_chatgpt(self, path, body=None, timeout=20):
        """Open a request with the sign-in. A token that is refused is renewed once."""
        token = self.account.token()
        try:
            return call(SERVICES["chatgpt"], path, token, body, timeout)
        except Trouble as error:
            if error.why != "key":
                raise
        return call(SERVICES["chatgpt"], path, self.account.token(token), body, timeout)

    def words(self, link, model, messages, timeout=90):
        """Ask one AI. @return its answer in pieces, as they arrive."""
        if link.kind == "qwen":
            yield from self.words_here(model, messages)
            return
        if link.kind == "chatgpt":
            with self.call_chatgpt("/responses", chatgpt.question(model, messages), timeout) as reply:
                yield from chatgpt.parts(reply)
            return
        body, more = dict(model=model, messages=messages, stream=True), quick(link, model)
        try:
            reply = call(link.service, "/chat/completions", link.key, {**body, **more}, timeout)
        except Trouble as error:
            if not more or error.why != "other":
                raise
            reply = call(link.service, "/chat/completions", link.key, body, timeout)
        with reply:
            yield from pieces(reply)

    def words_here(self, model, messages):
        """Ask Qwen on this PC. A slow PC may think long before the first word."""
        if not self.engine:
            raise Trouble("Qwen is not set up on this PC", "other")
        self.engine.busy += 1
        try:
            base, key = self.engine.ensure(model)
            body = dict(model=model, messages=messages, stream=True, cache_prompt=True, max_tokens=1536,
                        chat_template_kwargs=dict(enable_thinking=False))
            with call(replace(SERVICES["qwen"], base=base), "/chat/completions", key, body, 60) as reply:
                yield from pieces(reply)
        finally:
            self.engine.busy -= 1
            self.engine.last = time.time()

    def use_local(self, name):
        """Put a downloaded model in the list, or choose it there."""
        found = self.engine.downloaded()
        if name not in found:
            return
        self.pin()
        at = next((i for i, link in enumerate(self.links) if link.kind == "qwen"), None)
        if at is None:
            self.links.append(Link("qwen", "", name, found))
        else:
            self.links[at].model, self.links[at].models = name, found
        self.save()

    def delete_local(self, name):
        """Remove a model from the disk."""
        if not self.engine.delete(name):
            return
        self.pin()
        for link in [link for link in self.links if link.kind == "qwen"]:
            link.models = self.engine.downloaded()
            if not link.models:
                self.drop(link)
            elif link.model not in link.models:
                link.model = link.models[0]
        self.save()

    def starting(self, model):
        """@return whether this Qwen model still has to load."""
        return bool(self.engine) and model in qwen.MODELS and not self.engine.running(model)

    def warm(self):
        """Load Qwen before the question is typed, when it is the one that will be asked."""
        plan = self.plan()
        if not plan or plan[0][0].kind != "qwen" or not self.engine or not self.engine.there:
            return
        model = plan[0][1]

        def run():
            try:
                self.engine.ensure(model)
            except Exception:
                pass                    # The question will say what is wrong.
        if not self.engine.running(model):
            threading.Thread(target=run, daemon=True).start()

    def take(self, link, trouble):
        """Keep a link that works. A new key for a known service takes the place of the old one."""
        self.checking = False
        if trouble or not link.model:
            return
        self.wake(link.id)
        self.state.pop(link.id, None)
        self.pin()
        at = next((i for i, other in enumerate(self.links) if other.id == link.id), None)
        if at is None:
            self.links.append(link)
        else:
            if self.links[at].model in link.models:
                link.model = self.links[at].model
            self.links[at] = link
        self.save()

    def wake(self, key):
        self.resting = {name: until for name, until in self.resting.items() if name[0] != key}

    def renew(self, key, found):
        for link in self.links:
            if link.id == key and found != link.models:
                link.models = list(found)
                link.model = link.model if link.model in found else found[0]
                if self.picked and self.picked[:2] == key and self.picked[2] not in found:
                    self.picked = (*key, link.model)
                self.save()

    def choose(self, model, at=0):
        """Set the model a person likes best at one service."""
        if at < len(self.links) and model in self.links[at].models and model != self.links[at].model:
            self.pin()
            self.links[at].model = model
            if self.picked and self.picked[:2] == self.links[at].id:
                self.picked = (*self.picked[:2], model)
            self.save()

    def use(self, ident, model=""):
        """Answer with this one from the next question on, with this model or its preferred one."""
        link = next((link for link in self.links if link.id == ident), None)
        if not link:
            return
        now = (*link.id, model if model in link.models else link.model)
        if self.picked != now:
            self.picked = now
            self.recent = [now, *(one for one in self.recent if one != now)][:3]
            self.save()

    def raise_link(self, at):
        """Let this one step in a place earlier."""
        if 0 < at < len(self.links):
            self.pin()
            self.links[at - 1], self.links[at] = self.links[at], self.links[at - 1]
            self.save()

    def drop(self, link):
        """Take a link out of the list. A request to it ends, others go on."""
        self.pin()
        self.stopped.update(number for number, ident in self.asking.items() if ident == link.id)
        self.links.remove(link)
        self.wake(link.id)
        self.state.pop(link.id, None)
        self.recent = [one for one in self.recent if one[:2] != link.id]
        if not self.links:
            self.picked = None
        elif self.picked and self.picked[:2] == link.id:
            # Moving to an AI on this PC sends nothing anywhere. Moving to an online one is for the person to do.
            stays = next((other for other in self.links
                          if other.kind == "qwen" or local(other.service.base)), None)
            self.picked = (*stays.id, stays.model) if stays else False

    def remove(self, at):
        """Disconnect one AI and forget its key."""
        if at < len(self.links):
            link = self.links[at]
            self.drop(link)
            if link.kind == "chatgpt":
                self.sign_out()
            self.save()

    def sign_out(self):
        """Leave the ChatGPT account, here and at OpenAI."""
        leaving = self.account.sign_out()

        def run():
            leaving.join()
            if not leaving.ok:
                self.tell(self.failed, "Signed out here, but OpenAI did not confirm it. You can also remove Pacecrest in "
                                       "ChatGPT, under Settings")
        if leaving.ident:
            threading.Thread(target=run, daemon=True).start()

    def use_claude(self, on):
        """Ask through the Claude app while no AI is connected."""
        if on != self.claude:
            self.claude = on
            self.save()

    def set_pass_on(self, on):
        if on != self.pass_on:
            self.pass_on = on
            self.save()

    def set_cloud(self, on):
        if on != self.cloud:
            self.cloud = on
            self.save()

    def set_share(self, on):
        if on != self.share:
            self.share = on
            self.save()

    def rests(self, link):
        """@return the seconds until a link may answer again, 0 when it can now."""
        return max(0, round(self.resting.get((link.id, link.model), 0) - time.time()))

    @staticmethod
    def tell(signal, *values):
        try:
            signal.emit(*values)
        except RuntimeError:
            pass                        # Pacecrest is closing.

    def test(self):
        """Send a word to every AI in the list, one after another. Each answer comes with tested."""
        links = [replace(link) for link in self.links]

        def run():
            for link in links:
                try:
                    good = any([True for _ in self.words(link, link.model, [dict(role="user", content="Reply with OK.")], 45)])
                    say = "Works" if good else "Gave no answer"
                except Trouble as error:
                    good, say = False, str(error)
                except Exception:
                    good, say = False, "The connection broke off"
                self.tell(self.tested, link.id, say, good)
        threading.Thread(target=run, daemon=True).start()

    def plan(self):
        """@return the (link, model) pairs to ask, in order. The chosen one comes first. Others follow only
        with automatic fallback, and of those the ones that rest come last."""
        chosen = self.chosen()
        if not chosen:
            return []
        link, model = replace(chosen[0]), chosen[1]
        link.model = model
        if not self.pass_on:
            return [(link, model)]

        def stays(other):
            return other.kind == "qwen" or local(other.service.base) and not other.model.endswith(("-cloud", ":cloud"))
        kept = stays(link)              # What was meant to stay on this PC never goes online by itself.
        others = [replace(other) for other in self.links if other.id != link.id
                  and (stays(other) or not kept and self.cloud and not paid(other, other.model))]
        pairs = [(link, model), *((link, name) for name in spares(link))]
        pairs += [(other, name) for other in others for name in [other.model, *spares(other)]]
        now = time.time()
        pairs.sort(key=lambda pair: self.resting.get((pair[0].id, pair[1]), 0) > now)
        if not kept and not qwen.online():
            pairs.sort(key=lambda pair: pair[0].kind != "qwen")
        return pairs

    def reason(self, link, model, tried):
        """@return why this AI answers, empty when it is the one the person chose."""
        chosen = self.chosen()
        if not tried and link.kind == "qwen" and chosen and chosen[0].kind != "qwen" and not qwen.online():
            return f"You are offline. {model} on this PC answers."
        return self.why(link, model, tried)

    def ask(self, messages, *, pinned=None):
        """Send a conversation to the chosen AI.

        The AI and the model are fixed now: choosing another one meanwhile changes nothing here.
        @param messages a list, or a function that makes the list for a (link, model).
        @return the number that part and ended carry.
        """
        self.count += 1
        number = self.count
        plan, ready = ([(replace(pinned[0]), pinned[1])] if pinned else self.plan()), []
        first = (plan and self.chosen()[0].id, self.model)
        for link, model in plan:
            try:
                said = messages(link, model) if callable(messages) else messages
            except Trouble:
                continue                # It is too long for this one.
            if link.id != first[0] and not self.share:
                said = [m for m in said if m["role"] == "system"] + said[-1:]
            ready.append((link, model, said))
        if plan:
            self.asking[number] = first[0]

        def run():
            tried, out, waiting = [], {}, list(ready)     # out: links that are not asked any more
            while waiting and number not in self.stopped:
                link, model, said = waiting.pop(0)
                if link.id in out:
                    continue
                for again in (True, False):
                    try:
                        why = "" if (link.id, model) == first else self.reason(link, model, tried)
                        self.stream(number, link, model, said, why)
                        self.state.pop(link.id, None)
                        self.tell(self.ended, number, "")
                        return
                    except Trouble as error:
                        trouble = error
                    if trouble.why != "busy" or not again or number in self.stopped:
                        break
                    time.sleep(AGAIN)
                tried.append((link, trouble))
                if trouble.why in ("key", "limit", "offline"):
                    self.state[link.id] = trouble.why
                if trouble.why == "broken":     # Half an answer is on the screen: do not start another.
                    break
                if trouble.why == "limit":
                    self.resting[(link.id, model)] = time.time() + (trouble.wait or REST)
                    if link.kind not in PER_MODEL:
                        out[link.id] = trouble
                elif trouble.why in ("key", "offline"):
                    out[link.id] = trouble
                elif trouble.why == "model" and not pinned:
                    try:
                        found = self.models_of(link)
                        self.tell(self.renewed, link.id, found)
                        if found[0] != model and self.pass_on:
                            waiting.insert(0, (link, found[0], said))
                    except Exception:
                        out[link.id] = trouble
            self.tell(self.ended, number, "" if number in self.stopped else self.sum_up(tried))
        threading.Thread(target=run, daemon=True).start()
        return number

    def stream(self, number, link, model, messages, why):
        """Get one answer. @param why shown when it begins, empty for the AI that was asked for."""
        long = 0
        try:
            for text in self.words(link, model, messages):
                if number in self.stopped or long > LONGEST:
                    break
                if not long:
                    stays = link.kind == "qwen" or local(link.service.base) and not model.endswith(("-cloud", ":cloud"))
                    self.tell(self.by, number, dict(kind=link.kind, name="Qwen" if link.kind == "qwen"
                                                    else link.service.name, model=model, here=stays))
                    if why:
                        self.tell(self.answered, number, why)
                long += len(text)
                self.tell(self.part, number, text)
        except Trouble as error:
            if long:
                raise Trouble("The answer broke off. Ask again for the rest.", "broken") from None
            raise error
        except Exception:
            raise Trouble("The connection broke off. Try again.", "broken" if long else "busy") from None
        if not long and number not in self.stopped:
            raise Trouble(f"{link.service.name} gave no answer. Try other words or another model.", "other")

    @staticmethod
    def why(link, model, tried):
        """Why this AI answers and not the first one."""
        reason = str(tried[0][1]).split(". ")[0] if tried else "The first AI is resting after its limit"
        return f"Answered by {link.service.name} ({model}). {reason}."

    def sum_up(self, tried):
        """One message about everything that went wrong."""
        last = {}
        for link, trouble in tried:
            last[link.service.name] = trouble
        if not last:
            return "No AI is connected"
        if len(last) == 1:
            trouble = next(iter(last.values()))
            return str(trouble).rstrip(".") + "."
        return "None of your AIs could answer. " + " ".join(str(trouble).split(". ")[0].rstrip(".") + "."
                                                             for trouble in last.values())

    # Speech

    def ears(self):
        """@return the connected services that can write down speech, in order."""
        return [replace(link) for link in self.links if link.kind in EARS]

    def listen(self, sound, tongue, links):
        """Write down a recording. Run it in the background.

        @param sound a WAV file. @param tongue language code, or empty to find it. @param links from ears().
        """
        tried = []
        for link in links:
            for model in EARS[link.kind] or (link.model, *spares(link)):
                try:
                    if link.kind == "gemini":
                        return self.hear_in_chat(link, model, sound)
                    fields = {"model": model, "response_format": "json"} if link.kind != "mistral" else {"model": model}
                    if tongue:
                        fields["language"] = tongue
                    with call(link.service, "/audio/transcriptions", link.key, timeout=90,
                              form=as_form(fields, "said.wav", sound)) as reply:
                        return str(json.loads(reply.read(4 * 1024 ** 2)).get("text") or "")
                except Trouble as error:
                    tried.append((link, error))
                    if error.why == "key":
                        break
        raise Trouble(self.sum_up(tried) if tried else "Connect Groq, Gemini, Mistral or OpenAI first")

    @staticmethod
    def hear_in_chat(link, model, sound):
        content = [dict(type="text", text=HEAR),
                   dict(type="input_audio", input_audio=dict(data=base64.b64encode(sound).decode("ascii"), format="wav"))]
        with call(link.service, "/chat/completions", link.key,
                  dict(model=model, messages=[dict(role="user", content=content)], stream=True), 90) as reply:
            return "".join(pieces(reply))

    def stop(self, number):
        """Keep what has arrived and ignore the rest."""
        self.stopped.add(number)
