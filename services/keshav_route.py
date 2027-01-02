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
        r"about|to me|mean|say|show|look|looking)\b))")
SHOWN = re.compile(
    r"\b(?:look at|see|read|review|check|analy[sz]e|explain|describe|summari[sz]e|what(?:'s| is| do you see)?(?: on)?|"
    r"help (?:me )?with)\b[^.?!\n]{0,30}\b(?:my|the|this) screen\b|"
    r"^(?:so )?what am i (?:looking at|seeing)\b|\bwhat(?:'s| is| do you see) on (?:my|the) screen\b|"
    r"\bcan you see (?:my|the) screen\b", re.I)
POINTING = re.compile(r"\b(?:this|that) " + VISUAL + ENDS, re.I)
STOP = re.compile(r"(?:please )?(?:stop|cancel|quiet|be quiet|stop talking|stop listening)(?: please)?[.!]?", re.I)
RESET = re.compile(r"(?:please )?(?:forget|clear|reset|drop) (?:the |this |your |all )?(?:context|attachments?)[.!]?", re.I)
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


def route(text, *, attached=False, history=False, results=0):
    """@param attached a document, copied text or snapshot goes along anyway.
    @param history the chat already has messages, so "this chart" may mean one of them.
    @param results how many numbered search results are on offer.
    """
    said = text.strip()
    if STOP.fullmatch(said):
        return Route("stop")
    if RESET.fullmatch(said):
        return Route("reset")
    if "?" not in said and (found := REMEMBER.fullmatch(said.rstrip(".!"))):
        return Route("remember", text=found[1].strip())
    if results and (found := PICK.fullmatch(said)):
        word = found[2].lower()
        number = ORDINALS.get(word) or int(word)
        if number == -1:
            number = results
        if 1 <= number <= results:
            return Route("pick", verb="open" if found[1].lower() == "open" else "read", number=number)
    if not attached and (task := command(said)):
        return Route("files", verb=task[0], name=task[1])
    # Text that brings its own material (a colon, code, several lines) is not about the screen.
    if not attached and "\n" not in said and len(said) <= 160 and "\x60" not in said and ":" not in said:
        if SHOWN.search(said) or (not history and POINTING.search(said)):
            return Route("screen")
    return Route("answer")
