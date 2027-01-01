"""Looks for passwords, keys and personal numbers in text. Everything runs on this PC.

The rules are patterns, checksums, context words and a measure of randomness. No model, no network.
No set of rules finds every secret: treat the answer as a safety net, not as a promise.

@note Nothing here keeps, logs or returns the text it was given, apart from redact().
"""
import math
import re
from collections import Counter

ORDINARY = "ordinary"               # may be kept, searched and brought back
POTENTIAL = "potential"             # looks like a secret: handled like one
SENSITIVE = "sensitive"             # is a secret
UNCLASSIFIED = "unclassified"       # could not be checked completely

LONGEST = 500_000                   # characters that are checked; longer text counts as unchecked

UNSEEN = dict.fromkeys(map(ord, "\u00ad\u200b\u200c\u200d\u2060\ufeff"))     # would split a key without a trace

# Keys that are known by their shape. (pattern, a word that must be in the text, or "")
SHAPES = [(re.compile(pattern), hint) for pattern, hint in (
    (r"\bsk-[A-Za-z0-9_-]{20,}", "sk-"),                                  # OpenAI, Anthropic, OpenRouter, DeepSeek
    (r"\bAIza[0-9A-Za-z_-]{35}", "AIza"),                                 # Google
    (r"\bAQ\.[A-Za-z0-9_-]{30,}", "AQ."),                                 # Google, newer keys
    (r"\bya29\.[0-9A-Za-z_-]{20,}", "ya29."),                             # Google access token
    (r"(?<![\w/])1//0[0-9A-Za-z_-]{30,}", "1//0"),                        # Google refresh token
    (r"\bGOCSPX-[A-Za-z0-9_-]{20,}", "GOCSPX-"),
    (r"\bxai-[A-Za-z0-9]{20,}", "xai-"),                                  # Grok
    (r"\bgsk_[A-Za-z0-9]{20,}", "gsk_"),                                  # Groq
    (r"\bgh[pousr]_[A-Za-z0-9]{30,}", "gh"),                              # GitHub
    (r"\bgithub_pat_[A-Za-z0-9_]{22,}", "github_pat_"),
    (r"\bglpat-[A-Za-z0-9_-]{20,}", "glpat-"),                            # GitLab
    (r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b", "IA"),                             # AWS
    (r"\bxox[abeoprs]-[A-Za-z0-9-]{10,}", "xox"),                         # Slack
    (r"hooks\.slack\.com/services/T[A-Za-z0-9]+/B[A-Za-z0-9]+/[A-Za-z0-9]{10,}", "hooks.slack"),
    (r"discord(?:app)?\.com/api/webhooks/\d{10,}/[A-Za-z0-9_-]{30,}", "webhooks"),
    (r"\b(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,}", "k_"),                # Stripe
    (r"\bwhsec_[A-Za-z0-9]{24,}", "whsec_"),
    (r"\bSG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}", "SG."),             # SendGrid
    (r"\bSK[0-9a-f]{32}\b", "SK"),                                        # Twilio
    (r"\bnpm_[A-Za-z0-9]{36}", "npm_"),
    (r"\bpypi-AgEIcHlwaS5vcmc[A-Za-z0-9_-]{20,}", "pypi-"),
    (r"\bhf_[A-Za-z0-9]{30,}", "hf_"),                                    # Hugging Face
    (r"(?<!\d)\d{8,10}:AA[A-Za-z0-9_-]{32,35}", ":AA"),                   # Telegram bot
    (r"\b[A-Za-z0-9_~.]{3}\dQ~[A-Za-z0-9_~.-]{31,34}", "Q~"),             # Azure AD client secret
    (r"-----BEGIN [A-Z0-9 ]{0,30}PRIVATE KEY(?: BLOCK)?-----", "PRIVATE KEY"),
    (r"PuTTY-User-Key-File-\d", "PuTTY"),
)]
JWT = re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]*")
URL_LOGIN = re.compile(r"(?<![A-Za-z0-9+.-])[A-Za-z][A-Za-z0-9+.-]{1,20}://[^\s/:@'\"]{0,200}:([^\s/@'\"]{1,300})@")

# Only in text that a person sees: pages carry harmless values like these in their markup.
BEARER = re.compile(r"(?i)\b(?:bearer|basic)[ \t]{1,4}([A-Za-z0-9._~+/=-]{16,})")
ADDRESS_SECRET = re.compile(
    r"(?i)[?&#](access_token|refresh_token|id_token|auth_token|token|api_key|apikey|client_secret|secret|password|pwd"
    r"|sig|signature|x-amz-signature|x-amz-security-token|x-goog-signature|sessionid|session_token|otp|auth|key|code)"
    r"=([^&#\s\"'<>]{6,2000})")
AZURE = re.compile(r"(?i)\b(?:AccountKey|SharedAccessKey|SharedAccessSignature)=[A-Za-z0-9+/%&=._-]{20,}")
AWS_SECRET = re.compile(r"(?i)aws.{0,30}secret.{0,30}?['\"=: ]([A-Za-z0-9/+]{40})(?![A-Za-z0-9/+=])")
ASSIGNED = re.compile(
    r"(?i)(password|passwd|passphrase|passcode|pwd|secret|api[_ -]?key|access[_-]?key|private[_-]?key"
    r"|client[_-]?secret|credential|token|authorization)([A-Za-z0-9_]{0,24})(?:[\"'\]]{1,3})?"
    r"[ \t]{0,8}(?::=|=>|=|:)[ \t]{0,8}(?:(\"[^\"\r\n]{0,400}\")|('[^'\r\n]{0,400}')|([^\s,;&<>\"']{1,400}))")
NOT_A_SECRET_NAME = re.compile(r"(?i)url|uri|name|file|path|dir|type|len|field|label|input|box|expir|ttl|iz|count|limit"
                               r"|polic|regex|pattern|hint|reset|manager|page|form|endpoint|required|visible|_id$|^id$")
PLACEHOLDERS = {"none", "null", "nil", "true", "false", "undefined", "required", "optional", "string", "str", "password",
                "passwd", "secret", "token", "changeme", "example", "redacted", "hidden", "empty", "value", "yes", "no"}
SAID = re.compile(r"(?i)\b(?:password|passcode|passphrase|pwd|pin)[ \t]{1,4}(?:is|was)[ \t]{1,4}(\S{4,64})")
PIN = re.compile(r"(?i)\b(?:pin|cvv|cvc)(?:[ \t]{0,3}(?:code|number))?[ \t]{0,3}(?:is|:|=)?[ \t]{0,3}(\d{3,8})\b")
KEY_NEARBY = re.compile(r"(?i)\b(?:api|key|token|secret|credential)s?\b[^\n]{0,40}?(?<![A-Za-z0-9_-])"
                        r"([A-Za-z0-9_-]{20,200})(?![A-Za-z0-9_-])")

CARD = re.compile(r"(?<![\d.])(?:\d{4}([ -]?)\d{6}\1\d{5}|\d{4}([ -]?)\d{4}\2\d{4}\2\d{1,7}|\d{13,19})(?![\d.]?\d)")
SIN = re.compile(r"(?<![\d-])\d{3}([ -])\d{3}\1\d{3}(?![\d-])")
SIN_NAMED = re.compile(r"(?i)\b(?:SIN|social insurance)\b[^\d\n]{0,30}(\d{3}[ -]?\d{3}[ -]?\d{3})(?!\d)")
SSN = re.compile(r"(?<![\d-])(?!000|666|9)\d{3}-(?!00)\d{2}-(?!0000)\d{4}(?![\d-])")
LICENCE = re.compile(r"\b[A-Z]\d{4}[- ]\d{5}[- ]\d{5}\b")                  # Ontario driver's licence
NAMED_ID = re.compile(r"(?i)\b(?:passport|health card|OHIP|aadhaa?r|driver'?s? licen[cs]e)\b[^\n]{0,30}?"
                      r"(?<![A-Za-z0-9])([A-Z]{0,2}[ -]?\d{4}[ -]?\d{2,4}[ -]?\d{0,6})(?![A-Za-z0-9])")
IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?\b")
BANK = re.compile(r"(?i)\b(?:account (?:number|no\.?|#)|routing(?: number)?|transit(?: number)?)[^\d\n]{0,20}\d{5,17}\b")
BORN = re.compile(r"(?i)\b(?:date of birth|DOB|birth ?date)\b[^\n]{0,20}?\d{1,4}[/ .-]\d{1,2}[/ .-]\d{1,4}")
ONE_TIME = re.compile(r"(?i)(?:\b(?:verification|security|one[- ]?time|login|sign[- ]?in|auth(?:entication)?|2fa)[ -]?"
                      r"(?:code|password|pin)\b|\bOTP\b)[^\d\n]{0,25}\d{4,8}\b"
                      r"|\b\d{4,8}\b is your [^\n]{0,30}?\bcode\b")
BITLOCKER = re.compile(r"\b(?:\d{6}-){7}\d{6}\b")
RECOVERY_WORD = re.compile(r"(?i)\b(?:recovery|backup|scratch) (?:code|key)s?\b")
RECOVERY_CODE = re.compile(r"(?<![A-Za-z0-9])(?=[A-Za-z0-9 -]{0,8}\d)[A-Za-z0-9]{4,8}(?:-[A-Za-z0-9]{4,8}){1,6}(?![A-Za-z0-9])")
CODE_LINE = re.compile(r"(?m)^[ \t]{0,8}(?:\d{1,2}[.)][ \t]{0,3})?[0-9a-fA-F]{4,6}[- ][0-9a-fA-F]{4,6}[ \t]{0,8}\r?$")
PHRASE_WORD = re.compile(r"(?i)\b(?:seed|recovery|secret|mnemonic) (?:phrase|words)\b|\bmnemonic\b")
WORDS = re.compile(r"(?:\b[a-z]{3,8}\b[\s\d.,)]{1,6}){11,}\b[a-z]{3,8}\b")

LINK = re.compile(r"(?i)(?:https?://|www\.)\S+")
MAIL = re.compile(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}")
UUID = re.compile(r"(?i)\{?[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\}?")
FILE_NAME = re.compile(r"(?i)\.(?:txt|md|pdf|docx?|xlsx?|pptx?|png|jpe?g|gif|webp|svg|zip|exe|msi|py|js|ts|json|html?|css"
                       r"|csv|log|mp4|mp3|java|cs|cpp|h|yml|yaml|xml|ini)$")


def luhn(digits):
    """The check digit of cards and of Canadian social insurance numbers."""
    total = 0
    for place, digit in enumerate(reversed(digits)):
        number = int(digit) * (2 if place % 2 else 1)
        total += number - 9 if number > 9 else number
    return not total % 10


def is_card(digits):
    size, two, four = len(digits), int(digits[:2]), int(digits[:4])
    known = (digits[0] == "4" and size in (13, 16, 19) or (51 <= two <= 55 or 2221 <= four <= 2720) and size == 16
             or two in (34, 37) and size == 15 or (four == 6011 or two in (65, 62, 35, 64)) and 16 <= size <= 19
             or (two in (36, 38) or 300 <= int(digits[:3]) <= 305) and size == 14)
    return known and len(set(digits)) > 1 and luhn(digits)


def is_iban(text):
    plain = text.replace(" ", "")
    if not 15 <= len(plain) <= 34:
        return False
    return int("".join(str(int(char, 36)) for char in plain[4:] + plain[:4])) % 97 == 1


def entropy(text):
    """Bits per character: how random the text looks."""
    size = len(text)
    return -sum(n / size * math.log2(n / size) for n in Counter(text).values()) if size else 0.0


def mixed(text):
    return any(c.islower() for c in text) and any(c.isupper() for c in text) and any(c.isdigit() for c in text)


def lone(text):
    """A single word that looks like a made password or an unknown key."""
    if not 8 <= len(text) <= 300 or any(c.isspace() for c in text):
        return ""
    if (LINK.match(text) or MAIL.fullmatch(text) or UUID.fullmatch(text) or FILE_NAME.search(text)
            or "\\" in text or text.startswith(("/", "~/", "./", "#", "<", "{", "[")) or text.count("/") > 2
            or "(" in text):
        return ""
    if len(text) <= 64 and mixed(text) and any(c in "!@#$%^&*+=?~|" for c in text) and entropy(text) >= 2.8:
        return POTENTIAL
    if len(text) >= 24 and mixed(text) and "." not in text and entropy(text) >= 4.0:
        return POTENTIAL
    return ""


def placeholder(value, word):
    low = value.casefold()
    return (low in PLACEHOLDERS or low.startswith(("<", "${", "{{", "%", "$(", "$env", "process.env", "os.environ",
                                                     "env(", "getenv", "your_", "your-", "my_", "enter "))
            or "..." in value or "\u2026" in value or len(set(value)) < 2 or word in low)


def assigned(text):
    """@return the places where a password or key is given a value."""
    for found in ASSIGNED.finditer(text):
        word, rest = found[1].casefold(), found[2]
        if NOT_A_SECRET_NAME.search(rest) or (word == "token" and rest.casefold().startswith("s")):
            continue                            # token_url, max_tokens, passwordLength
        quoted = found[3] or found[4]
        value = quoted[1:-1] if quoted else found[5]
        short = 3 if word == "pwd" else 4
        if len(value) < short or placeholder(value, word.replace("_", "").replace(" ", "")):
            continue
        if value.isdigit() and word not in ("password", "passwd", "passphrase", "passcode", "pwd"):
            continue                            # a count, not a key
        if LINK.match(value):
            continue                            # an address is judged by the rules for addresses
        if not quoted:
            if any(c in value for c in "()[]{}") or re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+", value):
                continue                        # code that asks for the value
            plain = re.fullmatch(r"[A-Za-z_]+", value)
            if plain:
                # A bare word counts only on a line of its own, as in PASSWORD=letmein.
                start = text.rfind("\n", 0, found.start()) + 1
                end = text.find("\n", found.end())
                if (not re.fullmatch(r"[ \t]*(?:export[ \t]+|set[ \t]+)?[A-Za-z0-9_.-]*", text[start:found.start()])
                        or text[found.end():end if end >= 0 else None].strip()):
                    continue
        yield found.span(3 if found[3] else 4 if found[4] else 5)


def findings(text, visible=True):
    """@return (start, end, level) for everything that was found. @param visible also apply the rules for plain text."""
    for pattern, hint in SHAPES:
        if hint in text:
            for found in pattern.finditer(text):
                # A private key runs to its END line, and all of it is the secret.
                end = len(text) if "PRIVATE KEY" in found[0] or "PuTTY" in found[0] else found.end()
                yield found.start(), end, SENSITIVE
    if "eyJ" in text:
        yield from ((*found.span(), SENSITIVE) for found in JWT.finditer(text))
    if "://" in text:
        yield from ((*found.span(1), SENSITIVE) for found in URL_LOGIN.finditer(text)
                    if not placeholder(found[1], "password"))
    if not visible:
        return
    for found in BEARER.finditer(text):
        if any(c.isdigit() for c in found[1]) and any(c.isalpha() for c in found[1]):
            yield (*found.span(1), SENSITIVE)
    for found in ADDRESS_SECRET.finditer(text):
        name, value = found[1].casefold(), found[2]
        if placeholder(value, name):
            continue
        if name in ("key", "code", "auth") and not (len(value) >= 12 and any(c.isdigit() for c in value)
                                                    and any(c.isalpha() for c in value)):
            continue                            # ?key=title or ?code=CA are everyday addresses
        yield (*found.span(2), SENSITIVE)
    for pattern in (AZURE, AWS_SECRET, SSN, LICENCE, BITLOCKER):
        yield from ((*found.span(), SENSITIVE) for found in pattern.finditer(text))
    yield from ((*span, SENSITIVE) for span in assigned(text))
    for found in SAID.finditer(text):
        value = found[1].rstrip(".,;:!)\"'")
        if len(value) >= 4 and any(not c.isalpha() for c in value):
            yield (*found.span(1), SENSITIVE)
    yield from ((*found.span(1), SENSITIVE) for found in PIN.finditer(text))
    for found in KEY_NEARBY.finditer(text):
        value = found[1]
        if (any(c.isdigit() for c in value) and any(c.isalpha() for c in value) and entropy(value) >= 3.5
                and not UUID.fullmatch(value)):
            yield (*found.span(1), SENSITIVE)
    for found in CARD.finditer(text):
        if is_card(re.sub(r"[ -]", "", found[0])):
            yield (*found.span(), SENSITIVE)
    for found in SIN.finditer(text):
        if luhn(re.sub(r"\D", "", found[0])):
            yield (*found.span(), SENSITIVE)
    for pattern in (SIN_NAMED, NAMED_ID):
        for found in pattern.finditer(text):
            if sum(c.isdigit() for c in found[1]) >= 6:
                yield (*found.span(1), SENSITIVE)
    yield from ((*found.span(), SENSITIVE) for found in IBAN.finditer(text) if is_iban(found[0]))
    for pattern in (BANK, BORN, ONE_TIME):
        yield from ((*found.span(), POTENTIAL) for found in pattern.finditer(text))
    if RECOVERY_WORD.search(text):
        yield from ((*found.span(), SENSITIVE) for found in RECOVERY_CODE.finditer(text))
    codes = list(CODE_LINE.finditer(text))
    if len(codes) >= 4:
        yield from ((*found.span(), SENSITIVE) for found in codes)
    if PHRASE_WORD.search(text):
        yield from ((*found.span(), SENSITIVE) for found in WORDS.finditer(text))
    word = text.strip()
    level = lone(word)
    if level:
        at = text.find(word)
        yield at, at + len(word), level


def classify(text, markup=""):
    """Judge one copied item.

    @param text the plain text. @param markup its HTML or rich text, where hidden values can sit.
    @return ORDINARY, POTENTIAL, SENSITIVE or UNCLASSIFIED. Never raises, and never passes the text on.
    """
    try:
        if len(text) > LONGEST or len(markup) > LONGEST * 4:
            return UNCLASSIFIED
        worst = ORDINARY
        for part, visible in ((text, True), (markup, False)):
            if part:
                for _, _, level in findings(part.translate(UNSEEN), visible):
                    if level == SENSITIVE:
                        return SENSITIVE
                    worst = level
        return worst
    except Exception:           # A rule that fails must never let a secret through, and must not quote it.
        return UNCLASSIFIED


def redact(text):
    """@return the text with every finding cut out, or "" when what is left cannot be called ordinary."""
    if not text or len(text) > LONGEST:
        return ""
    clean = text.translate(UNSEEN)
    spans = sorted((start, end) for start, end, _ in findings(clean))
    if not spans:
        return ""
    parts, at = [], 0
    for start, end in spans:
        if start >= at:
            parts += (clean[at:start], "[removed]")
        at = max(at, end)
    result = "".join(parts) + clean[at:]
    return result if result.strip() != "[removed]" and classify(result) == ORDINARY else ""
