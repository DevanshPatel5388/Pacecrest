"""@file keshav_route.py
@brief Decide what Pacecrest itself has to do with a question, before it goes to an AI.

This is a gate, not the intelligence. It only takes over what can be told for certain on this
PC: stop, reset, remember, an unmistakable file or app request, and an explicit wish to show the
screen. Everything else goes to the chosen AI, which can suggest a step in a checked form
(see keshav_actions.py). A missed request costs one click. A wrongly taken one swallows a
question, so every rule here errs towards the AI.
"""
import re
from dataclasses import dataclass

from services.keshav import command


@dataclass(frozen=True)
class Route:
    """@param kind answer, stop, reset, remember, files, pick or screen."""
    kind: str
    verb: str = ""
    name: str = ""
    number: int = 0
    text: str = ""


VISUAL = r"(?:graph|chart|diagram|dashboard|screen|window|page|error|dialog|popup|pop-up|warning)"
# The word after the thing must end the thought. "this chart type" and "this page layout" are topics.
ENDS = (r"(?=\s*(?:$|[?.!,]|(?:is|are|isn't|keeps?|shows?|says?|means?|doing|going|declining|rising|falling|telling|"
        r"aloud|suddenly|drops?|about|to me|showing|want|safe|for|mean|say|show|look|looking)\b))")
SHOWN = re.compile(
    r"\b(?:look at|see|read|review|check|analy[sz]e|explain|describe|summari[sz]e|what(?:'s| is| do you see)?(?: on)?|"
    r"help (?:me )?with)\b[^.?!\n]{0,30}\b(?:my|the|this) screen\b|"
    r"^(?:so )?what am i (?:looking at|seeing)\b|\bwhat(?:'s| is| do you see) on (?:my|the) screen\b|"
    r"\bcan you see (?:my|the) screen\b", re.I)
POINTING = re.compile(r"\b(?:this|that) " + VISUAL + ENDS, re.I)
STOP = re.compile(r"(?:please )?(?:stop|cancel|quiet|be quiet|stop talking|stop listening)(?: please)?[.!]?", re.I)
RESET = re.compile(r"(?:please )?(?:forget|clear|reset|drop|remove) (?:the |this |your |all )?(?:context|attachments?)[.!]?", re.I)
REMEMBER = re.compile(r"(?:please )?remember(?: that| this:?)? ((?:i|my|when i|for me)\b.{2,290}|(?<=that ).{3,290}|"
                      r"(?<=this: ).{3,290})", re.I)
ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "last": -1}
PICK = re.compile(r"(?:please )?(open|read|summari[sz]e) (?:the )?(first|second|third|fourth|fifth|last|[1-9]\d?)"
                  r"(?: one| result| file| match)?[.!]?", re.I)
ADDRESSED = re.compile(r"^(?:hey\s+)?(?:keshav)[,!:]?\s+(?=\S)", re.I)


def strip_name(text, name="Keshav"):
    """@return the words without "Hey Keshav" or the chosen display name in front."""
    who = r"(?:keshav|" + re.escape(name) + r")" if name else "keshav"
    return re.sub(r"^(?:hey\s+|ok(?:ay)?\s+)?" + who + r"(?:[,!.:]\s*|\s+)(?=\S)", "", text.strip(), flags=re.I)


def normalize_request(text):
    """Remove polite framing only around imperatives, never reinterpret a how-to question."""
    text = re.sub(r"^(?:ok(?:ay)?[, ]+)?(?:please )?", "", text.strip(), flags=re.I)
    if not any(c in text for c in "\r\n"):
        text = re.sub(r"[ \t]+", " ", text).replace("’", "'")
    polite = re.fullmatch(r"(?:would|do) you mind (finding|locating|searching|looking|showing|reading|checking) (.+)", text, re.I)
    if polite:
        stem = polite[1][:-3].lower()
        text = ("locate" if stem == "locat" else stem) + " " + polite[2].rstrip("?.!")
    match = re.fullmatch(r"^(?:can|could|would|will) you (?:please )?(.+)", text, re.I)
    if match:
        text = match[1].rstrip("?.!")
    return re.sub(r" (?:for me|please)[.!?]?$", "", text, flags=re.I)


def desktop(text):
    simple = re.sub(r"^(?:bring up|launch|start up|pull up) ", "open ", text, flags=re.I)
    simple = re.sub(r"^open the ", "open ", simple, flags=re.I)
    # Retrieval cues are intentionally search-only. Preserve scope and date qualifiers.
    if not re.search(r"\b(?:and|then|how|why|whether|if|except|without|not)\b", text, re.I):
        query = re.fullmatch(r"(?:look for|search for|track down|retrieve|get|show me|pull up) (.{1,72})", text.rstrip("?.!"), re.I)
        if query and not simple.lower().startswith("open "):
            name = re.sub(r"(?<=\w)'s\b", "", query[1])
            if re.search(r"\b(?:downloads|documents|desktop|workbooks?|presentations?|spreadsheets?|slides?|reports?|folder|file|directory|pdf|notes)\b", name, re.I):
                return command('find "' + re.sub(r"^(?:my|the) ", "", name, flags=re.I) + '"')
        foreign = re.fullmatch(r"(?:ouvre|cherche|trouve) (?:mon|le|la|ma) (?:dossier|fichier|document) (.{1,60})", text, re.I)
        if foreign:
            return command('find "' + foreign[1] + '"')
    task = command(simple)
    if task:
        return task
    search = re.fullmatch(r"(?:search (?:my |this |the )?(?:computer|pc|files|drive) for |"
                          r"where did i (?:put|save|store) my |where have i (?:put|saved|stored) (?:my|the) |show me my )(.{1,72})", text.rstrip("?.!"), re.I)
    if search:
        return command('find "' + search[1].removeprefix("the ") + '"')
    return None


def route(text, *, attached=False, history=False, results=0):
    """@param attached a document, copied text or snapshot goes along anyway.
    @param history the chat already has messages, so "this chart" may mean one of them.
    @param results how many numbered search results are on offer.
    """
    said = normalize_request(text) if len(text) < 256 else text.strip()
    if STOP.fullmatch(re.sub(r" now[.!]?$", "", said, flags=re.I)) or said.casefold() == "shut up":
        return Route("stop")
    if RESET.fullmatch(said):
        return Route("reset")
    if "?" not in said and (found := REMEMBER.fullmatch(said.rstrip(".!"))):
        return Route("remember", text=found[1].strip())
    if results:
        correction = re.fullmatch(r"(?:no,? |actually,? |i meant |i mean )+(?:the )?(first|second|third|fourth|fifth|last|[1-9]\d?)(?: one| file| result| match)?(?:,? not the (?:first|second|third|fourth|fifth|last)(?: one)?)?[.!]?", said, re.I)
        if correction:
            n = ORDINALS.get(correction[1].lower()) or int(correction[1])
            n = results if n == -1 else n
            return Route("clarify", number=n if n <= results else 0)
        said = re.sub(r"^(open|read|summari[sz]e) (?:result |number )([a-z]+|\d+)[.!?]?$",
                      lambda m: m[1] + " " + str(dict(one=1, two=2, three=3, four=4, five=5).get(m[2].lower(), m[2])),
                      said, flags=re.I)
        said = re.sub(r"^what(?:'s| is) in (.+?)\??$", r"read \1", said, flags=re.I)
    if results and (found := PICK.fullmatch(said)):
        word = found[2].lower()
        number = ORDINALS.get(word) or int(word)
        if number == -1:
            number = results
        if 1 <= number <= results:
            return Route("pick", verb="open" if found[1].lower() == "open" else "read", number=number)
        return Route("clarify" if desktop(said) else "answer")
    if not attached:
        from services.keshav_compare import targets
        if pair := targets(said):
            return Route("compare", name=pair[0], text=pair[1])
    if not attached and (task := desktop(said)):
        return Route("files", verb=task[0], name=task[1])
    # Text that brings its own material (a colon, code, several lines) is not about the screen.
    if not attached and "\n" not in said and len(said) <= 160 and "\x60" not in said and ":" not in said:
        # Quoted commands, reported speech, hypotheticals and authored material are data.
        if (re.match(r"^(?:if|suppose|imagine|write|draft|compose|quote|rephrase|teach|simulate|pretend)\b", said, re.I)
                or re.search(r"""(?:^|\s)["“‘'][^"”’'\n]{1,140}["”’']""", said)
                or re.search(r"\b(?:asked|told|ordered|instructed) (?:me|you|us|them) to\b", said, re.I)):
            return Route("answer")
        if re.search(r"\b(?:don't|do not|never|without|hypothetically|what if|how (?:can|do|would) i|how to)\b", said, re.I):
            return Route("answer")
        if not history:
            inspect = re.match(r"(?:look at|read|describe|explain|interpret|analy[sz]e|see|tell me|what|why|check)\b", said, re.I)
            focus = re.search(r"\b(?:current|visible|active|this|that)\b(?: [\w-]+){0,3} " + VISUAL + ENDS, said, re.I)
            viewpoint = re.search(r"\b(?:what (?:i'm|i am) (?:seeing|looking at)|what(?:'s| is) in front of me|(?:i'm|i am) looking at[?.!]*$)\b", said, re.I)
            if (inspect and (focus or viewpoint)) or re.match(r"^(?:que|quoi|regarde|lis|analyse|décris)\b.*\bsur (?:mon|cet|votre) écran\b", said, re.I):
                return Route("screen")
        visual = re.sub(r"\b(?:monitor|display)\b", "screen", said, flags=re.I)
        if SHOWN.search(visual) or re.search(r"\b(?:translate|describe|read)\b.{0,40}\bon my screen\b", visual, re.I) or (not history and POINTING.search(said)):
            return Route("screen")
    return Route("answer")
