"""Local v1 adapter. Construct one session per trusted chat, never per model turn."""
import math
import re
import secrets
import sys
import threading
import time
from dataclasses import dataclass, field

from services import commands, discovery, intents
from services.sensitive import classify, ORDINARY


def token():
    return secrets.token_hex(16)


@dataclass(frozen=True)
class Request:
    session: str
    workflow: str
    capability: str
    request: str = field(default_factory=token)
    cancellation: str = field(default_factory=token)
    deadline: float = field(default_factory=lambda: time.monotonic() + 6)
    version: int = 1
    intent: intents.Intent | None = None
    query: str = ""
    reference: str = ""
    ordinal: int = 0
    name: str = ""
    depends_on: tuple[str, ...] = ()


@dataclass(frozen=True)
class Entity:
    reference: str
    ordinal: int
    name: str
    folder: bool
    size: int
    modified: float
    application: bool = False


@dataclass(frozen=True)
class Result:
    request: str
    session: str
    workflow: str
    state: str
    summary: str
    query: str = ""
    entities: tuple[Entity, ...] = ()
    followups: tuple[str, ...] = ()
    complete: bool = False
    verification: str = "none"
    excerpt: str = field(default="", repr=False)
    version: int = 1
    issues: tuple[str, ...] = ()

    @property
    def completed(self):
        return (self.request,) if self.state in ("success", "requested") else ()

    @property
    def error(self):
        return "" if self.complete else self.state


@dataclass(frozen=True)
class Capability:
    identifier: str
    purpose: str
    arguments: str
    permission: str
    risk: str
    verification: str
    available: bool = True
    platform: str = "local filesystem"
    version: int = 1
    cancellation: str = "cooperative until dispatch"
    output: str = "Result"


@dataclass(frozen=True)
class Snapshot:
    workflow: str
    expires: float
    matches: tuple
    entities: tuple[Entity, ...]
    scope: str
    applications: bool = False
    grants: tuple = ()


class Session:
    """Only the host supplies live grants, interactive approval and an opener."""
    def __init__(self, roots, approve=None, opener=None):
        self.roots, self.approve, self.opener = roots, approve, opener
        self.lock = threading.RLock()
        self.pending = {}
        self.reset()

    def reset(self):
        with self.lock:
            for event in self.pending.values():
                event.set()
            self.session = token()
            self.snapshots = {}
            self.seen = set()
            self.cancellations = set()
            self.receipts = {}

    def cancel(self, cancellation):
        if type(cancellation) is not str:
            return False
        with self.lock:
            event = self.pending.get(cancellation)
            if event:
                event.set()
            return bool(event)

    @staticmethod
    def versions():
        """The v1 wire shape remains supported; optional dependency receipts are additive."""
        return (1,)

    def capabilities(self):
        granted = any(commands.root_for(x) for x in self.roots())
        windows = sys.platform == "win32"
        return (
            Capability("apps", "Find registered applications", "name", "local registry", "low",
                       "registration", windows, "Windows"),
            Capability("launch", "Request application launch", "query + reference", "consent",
                       "sensitive", "dispatch only", windows and callable(self.approve), "Windows"),
            Capability("search", "Find files or folders", "find Intent", "approved roots", "low", "stat", granted),
            Capability("content", "Match local document text", "find Intent with content", "roots + consent", "sensitive",
                       "literal match", granted and callable(self.approve)),
            Capability("resolve", "Inspect one result", "query + ordinal, name or reference", "approved roots",
                       "low", "identity", granted),
            Capability("read", "Read a text excerpt", "query + reference", "roots + consent", "sensitive",
                       "descriptor identity", granted and callable(self.approve)),
            Capability("open", "Request local open", "query + reference", "roots + consent", "sensitive",
                       "dispatch only", granted and callable(self.approve) and callable(self.opener)),
        )

    def run(self, r):
        if (type(r) is not Request or type(r.version) is not int or r.version != 1
                or any(type(x) is not str or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", x)
                       for x in (r.session, r.workflow, r.request, r.cancellation, r.capability))
                or any(type(x) is not str or len(x) > 200 for x in (r.query, r.reference, r.name))
                or type(r.depends_on) is not tuple or len(r.depends_on) > 8
                or any(type(x) is not str or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", x) for x in r.depends_on)
                or len(set(r.depends_on)) != len(r.depends_on)
                or type(r.ordinal) is not int or not 0 <= r.ordinal <= commands.ADVANCED_RESULTS or type(r.deadline) not in (float, int)
                or not 0 < r.deadline < 1e12 or not math.isfinite(r.deadline)):
            return Result("", "", "", "invalid", "Malformed request.")

        def reply(state, summary, **kw):
            return Result(r.request, r.session, r.workflow, state, summary, **kw)

        event = threading.Event()
        def stopped():
            return event.is_set() or time.monotonic() >= r.deadline

        with self.lock:
            if r.session != self.session:
                return reply("expired", "Start a new session.")
            if r.request in self.seen or r.cancellation in self.cancellations:
                return reply("duplicate", "Use a fresh request and cancellation ID.")
            if len(self.pending) >= 4 or len(self.seen) >= 1024:
                return reply("busy", "Wait for active work or reset the session.")
            self.seen.add(r.request)
            self.cancellations.add(r.cancellation)
            for dependency in r.depends_on:
                receipt = self.receipts.get(dependency)
                # Partial discovery can support explicit selection, never an inferred open.
                if (not receipt or receipt[0] != r.workflow or
                        receipt[1] not in ("success", "requested", "partial_search") or
                        (receipt[2] and receipt[2] != r.query) or
                        (receipt[3] and r.reference != receipt[3])):
                    return reply("dependency_failed", "Previous step did not authorize this selection.")
            self.pending[r.cancellation] = event
        try:
            if not stopped():
                result = self._perform(r, stopped, reply)
                with self.lock:
                    if not stopped() or result.verification == "dispatch only":
                        if r.session == self.session:
                            state = ("partial_search" if result.state == "partial" and
                                     r.capability in ("search", "content", "apps") else result.state)
                            selection = result.entities[0].reference if r.capability == "resolve" and len(result.entities) == 1 else (r.reference if r.capability in ("read", "open", "launch") else "")
                            self.receipts[r.request] = (r.workflow, state, result.query or r.query, selection)
                        return result
                    if result.query and r.capability in ("search", "content", "apps"):
                        self.snapshots.pop(result.query, None)
            return reply("cancelled" if event.is_set() else "timeout", "Request stopped.")
        except (OSError, RuntimeError, ValueError, TypeError, OverflowError):
            return reply("failure", "Local operation failed.")
        finally:
            with self.lock:
                if self.pending.get(r.cancellation) is event:
                    self.pending.pop(r.cancellation, None)

    def _save(self, r, stopped, items, entities, scope="", applications=False, grants=()):
        with self.lock:
            if stopped() or r.session != self.session:
                return ""
            for key, snap in tuple(self.snapshots.items()):
                if time.monotonic() >= snap.expires:
                    self.snapshots.pop(key)
            if len(self.snapshots) >= 8:
                del self.snapshots[next(iter(self.snapshots))]
            query = token()
            self.snapshots[query] = Snapshot(r.workflow, time.monotonic()+120, items, entities, scope, applications, grants)
            return query

    def _perform(self, r, stopped, reply):
        caps = {c.identifier: c for c in self.capabilities()}
        op = r.capability
        if op not in caps:
            return reply("unsupported", "Unknown capability.")
        if not caps[op].available:
            return reply("denied", "Required access is unavailable.")
        if stopped():
            return reply("cancelled", "Request stopped.")
        if op == "apps":
            if (r.intent is not None or r.query or r.reference or r.ordinal or not commands.safe_words(r.name)
                    or not r.name.strip() or classify(r.name) != ORDINARY):
                return reply("invalid", "Provide an application name.")
            rank = commands.name_ranker(r.name)
            def order(app):
                score = rank(app.name)
                return (3 if score is None else score, app.name.casefold())
            apps = tuple(sorted(discovery.programs(r.name, stopped), key=order)[:commands.ADVANCED_RESULTS])
            entities = tuple(Entity(token(), n, app.name, False, 0, 0, True) for n, app in enumerate(apps, 1))
            query = self._save(r, stopped, apps, entities, applications=True)
            return reply("partial", "Registration coverage is limited.", query=query, entities=entities,
                         verification="registration", followups=("launch",) if apps and caps["launch"].available else ())
        if op in ("search", "content"):
            i = r.intent
            if (r.query or r.reference or r.ordinal or r.name or not intents.valid(i)
                    or i.action != "find" or i.kind not in ("file", "folder") or i.steps
                    or bool(i.criteria.content) != (op == "content")
                    or any(classify(x) != ORDINARY for x in (i.target, i.criteria.content) if x)):
                return reply("invalid", "Expected a local file or folder query.")
            scope = i.criteria.scope
            roots = discovery.scoped_roots(scope, self.roots())
            grants = commands.grant_snapshot(roots)
            roots = tuple(path for path, _ in grants)
            def authorized():
                return grants == commands.grant_snapshot(discovery.scoped_roots(scope, self.roots()))
            if op == "content" and self.approve(op, i) is not True:
                return reply("denied", "Content search declined.")
            if not roots or stopped() or not authorized():
                return reply("denied", "No available search scope.")
            found = commands.search(i, roots, cancelled=stopped, authorized=authorized, source=True)
            if not authorized():
                return reply("denied", "Search permission changed.")
            live = roots
            items = tuple(m for m in found.matches if not stopped() and commands.verified(m, live, source=True))
            entities = tuple(Entity(token(), n, m.path.name, m.folder, m.size, m.modified)
                             for n, m in enumerate(items, 1))
            complete = found.complete and len(items) == len(found.matches)
            query = self._save(r, stopped, items, entities, scope, grants=grants)
            return reply("success" if complete else "partial", "Search complete." if complete else "Some results may be missing.",
                         query=query, entities=entities, complete=complete, verification="identity", issues=found.issues,
                         followups=("resolve",) if items else ())

        if (r.intent is not None or not r.query or sum(map(bool, (r.reference, r.ordinal, r.name))) != 1
                or (op != "resolve" and not r.reference)):
            return reply("invalid", "Select one result.")
        with self.lock:
            snap = self.snapshots.get(r.query)
        if not snap or snap.workflow != r.workflow or time.monotonic() >= snap.expires:
            return reply("expired", "Search again.")
        choices = [e for e in snap.entities if e.reference == r.reference or e.ordinal == r.ordinal
                   or e.name.casefold() == r.name.casefold()]
        if len(choices) != 1:
            return reply("ambiguous" if choices else "missing", "Choose an available result by ordinal.")
        entity = choices[0]
        match = snap.matches[entity.ordinal-1]

        def active():
            with self.lock:
                return (self.snapshots.get(r.query) is snap and time.monotonic() < snap.expires
                        and not stopped())

        if snap.applications != (op == "launch"):
            return reply("invalid", "Wrong entity type.")
        if op == "launch":
            if not active() or self.approve(op, match) is not True:
                return reply("denied", "Launch declined.")
            if not active() or not discovery.launch(match, active):
                return reply("failure", "Registration changed or launch failed.")
            return reply("requested", "Launch requested.", complete=True, verification="dispatch only")

        def current():
            if not active():
                return None
            live = commands.grant_snapshot(discovery.scoped_roots(snap.scope, self.roots()))
            if any(g not in live for g in snap.grants):
                return None
            resolved = commands.verified(match, tuple(path for path, _ in snap.grants), source=True)
            return resolved if active() and all(g in commands.grant_snapshot(discovery.scoped_roots(snap.scope, self.roots())) for g in snap.grants) else None

        path = current()
        if not path:
            return reply("stale", "Access or file identity changed.")
        readable = not match.folder and path.suffix.casefold() in commands.TEXT_TYPES
        openable = match.folder or commands.openable(path)
        if op == "resolve":
            follow = tuple(k for k in ("open", "read") if caps[k].available and
                           (readable if k == "read" else openable))
            return reply("success", "Selection verified.", query=r.query, entities=(entity,), complete=True,
                         verification="identity", followups=follow)
        if op == "open" and not openable:
            return reply("unsupported", "Source files cannot be launched.")
        if op == "read" and not readable:
            return reply("unsupported", "Only plain text formats can be read.")
        if stopped() or self.approve(op, path) is not True:
            return reply("denied", "Action declined.")
        if current() != path or stopped():
            return reply("stale", "Selection changed.")
        if op == "open":
            # Admit dispatch once under the lock. Cancellation/reset before
            # admission wins; the host cannot undo dispatch once admitted.
            with self.lock:
                if not active():
                    return reply("cancelled", "Action stopped.")
            sent = self.opener(path)
            return reply("requested" if sent else "failure", "Open requested." if sent else "Open failed.",
                         complete=bool(sent), verification="dispatch only")
        text, _, truncated = commands.read_text(path, match.identity, 16384)
        if current() != path:
            return reply("stale", "Selection changed.")
        return reply("partial" if truncated else "success", "Approved local text.", excerpt=text,
                     complete=not truncated, verification="descriptor identity")
