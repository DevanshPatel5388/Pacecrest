"""Local compositional command grammar and capability contract.

No model output, document content or transcript is executable. Only validated
typed intents and resolved entity handles reach the dispatch boundary.
"""
import calendar
import re
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from services import commands as legacy

FILE_TYPES = {
    "pdf": (".pdf",), "spreadsheet": (".xlsx", ".ods", ".csv"),
    "presentation": (".pptx", ".odp"), "slide": (".pptx", ".odp"), "csv": (".csv",), "source file": tuple(sorted(legacy.SOURCE_TYPES)), "document": (".pdf", ".docx", ".odt", ".txt", ".md", ".rtf"),
    "word document": (".docx", ".odt"), "image": (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff"),
    "photo": (".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"),
    "video": (".mp4", ".mkv", ".webm"), "audio": (".mp3", ".wav", ".flac", ".m4a"),
    "text file": (".txt", ".md"), "screenshot": (".png", ".jpg", ".jpeg", ".webp"),
}
KINDS = {"folder": "folder", "directory": "folder", "file": "file", "note": "note",
         "project": "project", "workspace": "workspace", "website": "site", "site": "site",
         "app": "app", "application": "app", "program": "app", "settings": "setting", "utility": "utility"}
SETTINGS = {"display": "ms-settings:display", "sound": "ms-settings:sound", "bluetooth": "ms-settings:bluetooth",
            "microphone privacy": "ms-settings:privacy-microphone"}
UTILITIES = {"clipboard": "Clipboard", "shelf": "Shelf", "notes": "Notes", "tools": "Tools",
             "projects": "Projects", "today": "Today", "ask": "Ask"}
SCOPES = ("desktop", "documents", "downloads", "pictures", "videos", "music")
OPERATIONS = ("open", "parent", "copy_path", "metadata")
CONTROLS = ("pause", "play", "next", "previous", "snip", "stop_timer", "timer", "volume")
ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6,
            "last": -1, "other": -2, "previous": -3, **dict(zip(("seventh", "eighth", "ninth", "tenth", "eleventh", "twelfth"), range(7, 13)))}
MAX_STEPS = 3


@dataclass(frozen=True)
class Criteria:
    extensions: tuple = ()
    after: float | None = None
    before: float | None = None
    order: str = "relevance"
    scope: str = ""
    content: str = ""
    date_label: str = ""
    limit: int = 0
    created: bool = False


@dataclass(frozen=True)
class Intent:
    action: str
    target: str = ""
    kind: str = ""
    value: int = 0
    criteria: Criteria = Criteria()
    steps: tuple = ()
    reference: int = 0
    confidence: str = "explicit"
    source: str = "local"


@dataclass(frozen=True)
class Result:
    state: str
    message: str
    count: int = 0
    complete: bool = True
    completed: tuple = ()


def valid(intent):
    """Public adapter boundary. Strict types and bounded fields; no paths or handlers."""
    if type(intent) is not Intent or type(intent.criteria) is not Criteria:
        return False
    c = intent.criteria
    if not all(type(value) is str for value in (intent.action, intent.source, intent.confidence, c.scope, c.order)):
        return False
    if not (type(intent.target) is str and type(intent.kind) is str and
            type(intent.value) is int and type(intent.reference) is int and
            type(intent.steps) is tuple and type(c.extensions) is tuple and
            type(c.created) is bool and (not c.created or c.after is not None) and
            type(c.limit) is int and 0 <= c.limit <= 20 and
            all(type(s) is str and s in legacy.DOCUMENTS for s in c.extensions) and
            all(t is None or (type(t) in (int, float) and -2208988800 <= t <= 7258118400)
                for t in (c.after, c.before)) and
            (c.after is None or c.before is None or c.after < c.before) and
            c.order in ("relevance", "recent", "oldest", "largest", "smallest") and
            c.scope in ("", *SCOPES) and
            type(c.content) is str and (not c.content or legacy.safe_words(c.content)) and
            type(c.date_label) is str and len(c.date_label) <= 80 and
            len(intent.steps) <= MAX_STEPS and all(type(s) is str and s in OPERATIONS for s in intent.steps) and
            len(set(intent.steps)) == len(intent.steps) and
            all(s not in ("open", "parent") for s in intent.steps[:-1]) and
            intent.kind in ("", *set(KINDS.values())) and
            intent.source in ("local", "provider", "adapter") and
            intent.confidence in ("explicit", "inferred", "suggested")):
        return False
    if intent.source == "provider" and (intent.action != "find" or intent.steps or intent.reference or c.content):
        return False
    if intent.action in ("open", "find", "switch"):
        return (not intent.reference and (legacy.safe_words(intent.target) or
                (not intent.target and (intent.kind in ("file", "folder") or bool(c.extensions)))) and
                (not intent.steps or intent.kind in ("", "file", "folder")) and
                (c == Criteria() or intent.kind in ("", "file", "folder")) and
                (intent.action != "switch" or intent.kind == "app"))
    if intent.action == "reference":
        return not intent.target and not intent.kind and -3 <= intent.reference <= 70 and bool(intent.steps)
    if intent.action == "refine":
        return not intent.target and not intent.steps and c != Criteria()
    if intent.action in ("next_page", "previous_page", "clear", "cancel"):
        return not intent.target and not intent.steps and c == Criteria()
    if intent.action in CONTROLS:
        return (not intent.target and not intent.steps and c == Criteria() and
                (1 <= intent.value <= 86400 if intent.action == "timer" else
                 0 <= intent.value <= 100 if intent.action == "volume" else intent.value == 0))
    return False


def clean(text):
    if not isinstance(text, str) or len(text) > 250:
        return ""
    # Check before Unicode normalization, including bidi/control characters.
    import unicodedata
    if any(unicodedata.category(x).startswith("C") for x in text):
        return ""
    text = legacy.normalize(text).strip(" .!?")
    text = re.sub(r"^(?:hey keshav[, ]+)?(?:please )?(?:(?:can|could|would|will) you )?(?:please )?", "", text)
    return re.sub(r"(?: for me)?(?:,? please)?$", "", text).strip()


def constraints(text, now):
    """Extract explicit modifiers. Dates use local calendar boundaries."""
    c = Criteria()
    scope = re.search(r" (?:in|from|under) (?:my |the )?(" + "|".join(SCOPES) + r")(?: folder)?$", text)
    if scope:
        c = replace(c, scope=scope[1])
        text = text[:scope.start()]
    content = re.search(r" (?:containing|mentioning|with (?:the )?text|that contain(?:s)?) (.+)$", text)
    if not content:
        # "PDF about X" is a literal document-content search, not semantic AI.
        kinds = ("pdf", "document", "word document", "spreadsheet", "presentation", "text file")
        label = "|".join(re.escape(k) + "s?" for k in kinds)
        content = re.search(r"^(?:the |my |all |a |an )*(?:" + label + r")( about )(.+)$", text)
        if content:
            topic = content[2]
            text = text[:content.start(1)]
            c = replace(c, content=topic)
            content = None
    if content:
        c = replace(c, content=content[1])
        text = text[:content.start()]
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    month = day.replace(day=1)
    week = day - timedelta(days=day.weekday())
    # Calendar week/month (not rolling 7/30 days).
    dates = {
        "today": (day, day + timedelta(days=1)),
        "yesterday": (day - timedelta(days=1), day),
        "this morning": (day, day + timedelta(hours=12)),
        "last week": (week - timedelta(days=7), week),
        "this week": (week, week + timedelta(days=7)),
        "last month": ((month - timedelta(days=1)).replace(day=1), month),
        "this month": (month, (month + timedelta(days=32)).replace(day=1)),
        "earlier": (day, now),
        "past week": (now-timedelta(days=7), now),
    }
    for i, name in enumerate(calendar.month_name):
        if i:
            year = now.year - (i > now.month)
            begin = day.replace(year=year, month=i, day=1)
            dates["in " + name.casefold()] = (begin, (begin + timedelta(days=32)).replace(day=1))
    for match in re.finditer(r"\b(?:in the )?(?:past|last) ([1-9][0-9]?) days\b", text):
        days = int(match[1])
        dates[match[0]] = (now - timedelta(days=days), now)
    pattern = "|".join(sorted(dates, key=len, reverse=True))
    m = re.search(r"(?:^| )(?:that )?(?:i (?:worked on|edited|modified|updated|revised|created|saved|downloaded|was working on) |(?:edited|modified|updated|revised|saved|downloaded|from|created) )?(?:sometime )?(" + pattern + r")$", text)
    if m:
        begin, end = dates[m[1]]
        created = "created" in m[0]
        c = replace(c, after=begin.timestamp(), before=end.timestamp(), created=created,
                    date_label=("Created " if created else "Modified ") + m[1])
        if "downloaded" in m[0]:
            c = replace(c, scope="downloads", date_label="Downloads · modified " + m[1])
        text = text[:m.start()].strip()
    for pattern, order in ((r"\b(?:latest|newest|most recent|recently|recent|newer)\b", "recent"),
                           (r"\b(?:oldest|earliest|older)\b", "oldest"),
                           (r"\b(?:largest|biggest)\b", "largest"), (r"\bsmallest\b", "smallest")):
        if re.search(pattern, text):
            c = replace(c, order=order)
            text = re.sub(pattern, "", text, count=1)
            break
    text = re.sub(r"\s+(?:that )?i (?:edited|modified|updated|revised|saved|worked on)$", "", text.strip())
    if "downloaded " in text or text.endswith(" downloaded"):
        c = replace(c, scope="downloads")
        text = re.sub(r"\bdownloaded\b", "", text)
    text = " ".join(text.split())
    text = re.sub(r"^(?:(?:the|my|all|a|an) )+", "", text)
    m = re.match(r"(\w+) (.+)", text)
    if m and (n := legacy.number(m[1])) is not None and 1 <= n <= 20:
        c = replace(c, limit=n)
        text = m[2]
    text = re.sub(r"\bversion of (?:my |the )?", "", text)
    text = re.sub(r" i (?:worked on|edited|was working on)$", "", text)
    return text.strip(), c


def entity(text, c):
    # "PDF files", "video files", etc. are type labels, not filename tokens.
    text = re.sub(r"\b(" + "|".join(re.escape(t) + "s?" for t in FILE_TYPES) + r") files?$", r"\1", text)
    # Match type words at the edges, never remove them from arbitrary names.
    kind = ""
    for name in sorted((*FILE_TYPES, *KINDS), key=len, reverse=True):
        forms = (name, name + "s", name[:-1] + "ies" if name.endswith("y") else name + "es")
        for form in forms:
            at_start = text == form or text.startswith(form + " ")
            at_end = text.endswith(" " + form)
            if at_start or at_end:
                if name in FILE_TYPES:
                    c = replace(c, extensions=FILE_TYPES[name])
                    kind = "file"
                    # Screenshots are a name heuristic, not falsely classified images.
                    if name == "screenshot":
                        return ("screenshot", kind, c)
                else:
                    kind = KINDS[name]
                text = (text[len(form):] if at_start else text[:-len(form)]).strip()
                return text, kind, c
    # Arbitrary supported filename suffix, e.g. "report.xlsx".
    suffix = "." + text.rsplit(".", 1)[-1] if "." in text else ""
    if suffix in legacy.DOCUMENTS:
        return text, "file", replace(c, extensions=(suffix,))
    return text, kind, c


def parse(text, now=None):
    words = clean(text)
    if not words or not legacy.safe_words(words):
        # Percent and punctuation are permitted by safe_words; raw paths are not.
        return None
    now = now or datetime.now()
    if words in ("cancel", "stop search", "cancel search", "stop command"):
        return Intent("cancel")
    if words in ("clear context", "forget that", "reset context", "clear command context"):
        return Intent("clear")
    if words in ("next page", "more results", "show more", "next results"):
        return Intent("next_page")
    if words in ("previous page", "back a page", "previous results"):
        return Intent("previous_page")
    if re.search(r"\b(?:if i|hypothetically|as an example|for example|how to|what happens if)\b", words):
        return None
    words = re.sub(r"^(?:bring up|pull up) (?=(?:the )?(?:\w+|\d+) (?:search )?result$)", "open ", words)
    correction = re.fullmatch(r"(?:actually,? |no,? )+(?:i meant )?(?:the |a |an )?(.+?)(?:,? not (?:the |a |an )?.+)?", words)
    if correction:
        target, kind, criteria = entity(correction[1], Criteria())
        if kind == "file" and criteria.extensions and not target:
            return Intent("refine", criteria=criteria)
    # Explicitly unsupported meeting/history context, conditional and vague references.
    if re.search(r"\b(?:before|after) (?:my|the|our) (?:meeting|call|appointment)\b", words):
        return None
    if re.match(r"^(?:find|fnd|show|search|look|locate|retrieve|list|where)\b", words) and re.search(r"\b(?:containing|mentioning|with text) (?:that|this|the same)\b", words):
        return None
    words = re.sub(r"^(?:choose|select) (?=(?:the )?(?:\w+|\d+) (?:file|folder|result|one)$)", "open ", words)
    words = re.sub(r"^open (?:the )?(?:result|file) (?:number |#)?([0-9]{1,2})$", r"open \1", words)
    old = legacy.parse(words)
    if old and old.action in CONTROLS:
        return Intent(old.action, value=old.value)
    # Only same-entity dependent steps. Never partially execute a mixed request.
    steps = []
    parts = re.split(r"\s+(?:and then|and|then)\s+", words)
    if len(parts) > 1:
        words = parts.pop(0)
        for part in parts:
            if re.fullmatch(r"(?:open|show|reveal|go to) (?:its |the |that )?(?:containing|parent) (?:folder|directory)", part):
                steps.append("parent")
            elif re.fullmatch(r"(?:open|show) (?:it|them|that file)", part):
                steps.append("open")
            elif re.fullmatch(r"copy (?:its |the |their )?(?:file )?paths?", part):
                steps.append("copy_path")
            elif re.fullmatch(r"(?:show|display|list) (?:its |their |the )?(?:file )?(?:details|metadata|locations?)", part):
                steps.append("metadata")
            else:
                return None
    ref = re.fullmatch(r"(open|show|copy|reveal|take me to|go to) (.+)", words)
    if ref:
        target = re.sub(r"^(?:the|that|its|same|previous) ", "", ref[2]).removesuffix(" instead")
        operation = "open"
        if "path" in target and ref[1] == "copy":
            operation, target = "copy_path", re.sub(r"(?:file )?path(?: of (?:the )?)?", "", target).strip()
        elif ref[1] in ("reveal", "take me to", "go to") or target.startswith(("containing folder", "containing directory", "parent folder", "parent directory")):
            if re.search(r"\b(?:that|it|its|previous|parent)\b", target) or target in ("folder", "directory", "containing folder", "containing directory"):
                operation, target = "parent", "it"
            else:
                operation = ""
        elif ref[1] == "show" and target in ("details", "metadata", "file details", "location"):
            operation, target = "metadata", "it"
        elif ref[1] == "copy":
            operation = ""
        target = re.sub(r" (?:(?:search |matching )?result|one|file|folder|application)$", "", target)
        if ref[2].startswith(("previous ", "the previously selected ")):
            target = "previous"
        if operation and (target in ("it", "file", "folder", "document", "application", "") or
                          target in ORDINALS or target.isdecimal() and len(target) <= 2):
            n = ORDINALS.get(target, int(target) if target.isdecimal() else 0)
            result = Intent("reference", steps=(operation, *steps), reference=n)
            return result if valid(result) else None
    if re.fullmatch(r"(?:find|show|locate) the (?:older|newer|latest) version of (?:this|that) (?:document|file)", words):
        return Intent("refine", criteria=Criteria(order="oldest" if "older" in words else "recent"))
    if re.match(r"^(?:no,? )?(?:i meant )?(?:the |that )?(?:one|document|file|folder|version|newer|older|other)\b", words):
        if re.fullmatch(r"(?:no,? )?(?:i meant )?(?:the )?other(?: one| file| folder)?", words):
            return Intent("reference", steps=("open",), reference=-2)
        _, c = constraints(words, now)
        if c != Criteria():
            return Intent("refine", criteria=c)
    m = re.fullmatch(r"(open|opn|pull up|bring up|take me to|go to|launch|start|switch to|find|fnd|search for|look for|locate|retrieve|track down|look up|list|show me|show|where is|where are|i need|i want to see|resume) (.+)", words)
    if not m:
        return None
    verb, text = m.groups()
    action = "open" if verb in ("open", "opn", "pull up", "bring up", "take me to", "go to", "launch", "start", "resume") else "switch" if verb == "switch to" else "find"
    text, c = constraints(text, now)
    if re.search(r"\b(?:last|next) (?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", text):
        return None
    # Generic relational phrase uses a literal folder name, not a learned association.
    relation = re.fullmatch(r"(?:folder|directory) (?:where i keep|for|with) (?:my |the )?(.+)", text)
    if relation:
        text = relation[1] + " folder"
    text, kind, c = entity(text, c)
    text = re.sub(r"^(?:(?:the|my|a|an) )+", "", text)
    if verb in ("open", "show", "go to", "take me to") and text in UTILITIES and kind in ("", "utility"):
        kind = "utility"
    if verb in ("launch", "start", "switch to"):
        kind = "app"
    if verb == "resume" and kind != "workspace":
        return None
    if not text and c.scope and kind == "":
        text, kind = c.scope, "folder"
    if text in SCOPES and kind in ("", "folder") and c == Criteria():
        kind = "folder"
    text = re.sub(r"^(?:called|named|about|related to|matching) ", "", text)
    if " about " in text:
        # Explicit topic words are name matching, not semantic content.
        text = text.replace(" about ", " ").strip()
    result = Intent(action, text, kind, criteria=c, steps=tuple(steps),
                    confidence="inferred" if verb in ("opn", "fnd", "i need", "i want to see") else "explicit")
    return result if valid(result) else None


def from_provider(raw):
    """Only allow a small search suggestion schema; nothing executable."""
    import json
    if not isinstance(raw, str) or len(raw) > 1200:
        return None
    try:
        data = json.loads(raw)
        if type(data) is not dict or set(data) != {"target", "kind"}:
            return None
        intent = Intent("find", data["target"], data["kind"], confidence="suggested", source="provider")
        return intent if intent.kind in ("", "file", "folder", "app", "note", "project", "workspace", "site") and valid(intent) else None
    except (ValueError, TypeError):
        return None
