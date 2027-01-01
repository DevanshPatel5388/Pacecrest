"""What a clip is, and what can be done with it on this PC. No function here uses the network.

Nothing that was copied is ever run: code is only read, and programs are never started from a copied path.
"""
import difflib
import json
import re
from pathlib import PureWindowsPath
from urllib.parse import unquote, urlsplit
from xml.dom import minidom

from history import LINK

TEXT, JSON, URL, EMAIL, PATH, CODE = "Text", "JSON", "Link", "Email", "Path", "Code"

MAIL = re.compile(r"(?:mailto:)?([^@\s<>\"',;]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,24})")
DRIVE = re.compile(r"[A-Za-z]:[\\/][^<>:\"|?*\r\n]{0,400}|\\\\[^\\/\r\n]{1,100}\\[^<>:\"|?*\r\n]{1,400}")
RUNS = {".exe", ".com", ".bat", ".cmd", ".ps1", ".psm1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".msi", ".msp",
        ".lnk", ".scr", ".pif", ".cpl", ".hta", ".reg", ".jar", ".py", ".pyw", ".url", ".appref-ms", ".msc", ".inf"}
CLUES = [re.compile(pattern, re.M) for pattern in (
    r"^\s{0,40}(?:def|class|import|from \S{1,80} import|function|const|let|var|public|private|static|#include)\b",
    r"[;{}]\s{0,8}$", r"=>|->|:=|==|!=|&&|\|\|", r"^\s{0,40}(?:if|for|while|return|else|try|catch)\b.{0,200}[:({;]",
    r"^\s{0,40}</?[A-Za-z][^>\n]{0,200}>", r"(?i)\bSELECT\b.{1,200}\bFROM\b", r"\w\([^()\n]{0,120}\)")]
LOOKED_AT = 20_000          # characters that decide what a clip is

# Only names that are known to do nothing but follow the reader around.
TRACKING = {"fbclid", "gclid", "dclid", "gbraid", "wbraid", "msclkid", "yclid", "twclid", "ttclid", "li_fat_id",
            "mc_cid", "mc_eid", "mkt_tok", "_hsenc", "_hsmi", "vero_id", "oly_anon_id", "oly_enc_id", "rb_clickid",
            "s_cid", "igshid"}
SITE_TRACKING = {"youtube.com": {"si", "pp", "feature"}, "youtu.be": {"si", "feature"}, "spotify.com": {"si"},
                 "instagram.com": {"igsh"}, "x.com": {"ref_src", "ref_url"}, "twitter.com": {"ref_src", "ref_url"}}
SIGNED = {"sig", "signature", "x-amz-signature", "x-goog-signature", "hmac", "key-pair-id", "policy", "hash"}


def kind_of(text):
    """@return what the text is: JSON, Link, Email, Path, Code or Text."""
    plain = text.strip()
    one = "\n" not in plain
    if one and LINK.fullmatch(plain):
        return URL
    if one and MAIL.fullmatch(plain):
        return EMAIL
    if one and DRIVE.fullmatch(plain.strip('"')):
        return PATH
    if plain[:1] in "{[" and len(plain) <= LOOKED_AT * 10:
        try:
            json.loads(plain)
            return JSON
        except (ValueError, RecursionError):
            pass
    head = plain[:LOOKED_AT]
    return CODE if not one and sum(bool(clue.search(head)) for clue in CLUES) >= 2 else TEXT


def path_in(text):
    return text.strip().strip('"')


def runs(path):
    """Tell if opening a file would run something."""
    return PureWindowsPath(path).suffix.casefold() in RUNS


def counts(text):
    words, lines = len(text.split()), len(text.splitlines())
    return f"{words} {'word' if words == 1 else 'words'} \u2022 {len(text)} characters \u2022 {lines} " \
           f"{'line' if lines == 1 else 'lines'}"


def squeeze(text):
    """Take out spaces and empty lines that carry nothing. The indent of a line stays."""
    lines = [re.sub(r"(?<=\S)[ \t\u00a0]{2,}", " ", line).rstrip() for line in text.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip("\n")


def sentence(text):
    return re.sub(r"(^|[.!?]\s+)([^\W\d_])", lambda found: found[1] + found[2].upper(), text.lower())


CASES = {"UPPER CASE": str.upper, "lower case": str.lower, "Title Case": str.title, "Sentence case": sentence}


def read_json(text):
    try:
        return json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError(f"Not valid JSON: {error.msg}, line {error.lineno}, column {error.colno}") from None
    except RecursionError:
        raise ValueError("This JSON is nested too deeply") from None


def format_json(text):
    return json.dumps(read_json(text), ensure_ascii=False, indent=2)


def minify_json(text):
    return json.dumps(read_json(text), ensure_ascii=False, separators=(",", ":"))


def check_json(text):
    value = read_json(text)
    size = len(value) if isinstance(value, (dict, list)) else 1
    what = "object" if isinstance(value, dict) else "list" if isinstance(value, list) else "value"
    return f"Valid JSON \u2022 {what} with {size} {'entry' if size == 1 else 'entries'}"


def _scalar(value):
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return json.dumps(value)
    if isinstance(value, (dict, list)):
        return "{}" if isinstance(value, dict) else "[]"
    plain = re.fullmatch(r"[A-Za-z_](?:[A-Za-z0-9_ ./-]{0,200}[A-Za-z0-9_])?", value)
    if plain and value.casefold() not in ("true", "false", "null", "yes", "no", "on", "off"):
        return value
    return json.dumps(value, ensure_ascii=False)        # Also a valid quoted string in YAML.


def _yaml(value, depth):
    pad = "  " * depth
    if isinstance(value, dict) and value:
        for key, item in value.items():
            if isinstance(item, (dict, list)) and item:
                yield f"{pad}{_scalar(key)}:"
                yield from _yaml(item, depth + 1)
            else:
                yield f"{pad}{_scalar(key)}: {_scalar(item)}"
    elif isinstance(value, list) and value:
        for item in value:
            if isinstance(item, (dict, list)) and item:
                first, *rest = _yaml(item, depth + 1)
                yield f"{pad}- {first.lstrip()}"
                yield from rest
            else:
                yield f"{pad}- {_scalar(item)}"
    else:
        yield f"{pad}{_scalar(value)}"


def to_yaml(text):
    try:
        return "\n".join(_yaml(read_json(text), 0))
    except RecursionError:
        raise ValueError("This JSON is nested too deeply") from None


def format_xml(text):
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise ValueError("XML with its own definitions is left as it is")
    try:
        pretty = minidom.parseString(text.strip()).toprettyxml(indent="  ")
    except Exception:
        raise ValueError("Not valid XML") from None
    return "\n".join(line for line in pretty.splitlines()[1:] if line.strip())


def format_code(text, kind):
    """Format JSON and XML. Other code only loses spaces at the ends of lines, so its meaning cannot change."""
    if kind == JSON:
        return format_json(text)
    if text.lstrip().startswith("<"):
        return format_xml(text)
    return "\n".join(line.rstrip() for line in text.splitlines()).strip("\n")


def address(link):
    link = link.strip()
    return link if "://" in link else "https://" + link


def domain(text):
    """@return the site of a link or of an e-mail address."""
    found = MAIL.fullmatch(text.strip())
    if found:
        return found[1].rsplit("@", 1)[1].lower()
    try:
        return urlsplit(address(text)).hostname or ""
    except ValueError:
        return ""


def clean_link(link):
    """Take the tracking out of a link. Every other part stays exactly as it was written.

    @return (the link, the names that were removed). A signed link is never changed and raises ValueError.
    """
    link = link.strip()
    base, mark, fragment = link.partition("#")
    head, _, query = base.partition("?")
    parts = query.split("&") if query else []
    names = [unquote(part.partition("=")[0]).casefold() for part in parts]
    if SIGNED & set(names):
        raise ValueError("This link is signed, so it is left as it is")
    host = domain(head)
    extra = set().union(*(found for site, found in SITE_TRACKING.items() if host == site or host.endswith("." + site)))
    gone = [name for name in names if name.startswith("utm_") or name in TRACKING | extra]
    kept = [part for part, name in zip(parts, names) if name not in gone]
    return head + ("?" + "&".join(kept) if kept else "") + mark + fragment, gone


def compare(first, second, as_json=False):
    """@return the lines that differ, with - for the first and + for the second."""
    if as_json:
        first, second = (json.dumps(read_json(t), ensure_ascii=False, indent=2, sort_keys=True) for t in (first, second))
    a, b = first.splitlines(), second.splitlines()
    if len(a) + len(b) > 6000:
        raise ValueError("These two are too long to compare here")
    lines = list(difflib.unified_diff(a, b, "first", "second", lineterm="", n=2))
    return "\n".join(lines[2:]) if lines else "No differences"


def merge(texts):
    return "\n".join(text.strip("\n") for text in texts)


def without_repeats(texts):
    """Every line of the chosen texts once, in the order it first appears."""
    return "\n".join(dict.fromkeys(line for text in texts for line in text.splitlines()))
