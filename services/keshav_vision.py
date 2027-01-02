"""@file keshav_vision.py
@brief Find out whether a model can look at pictures, from what its service says about it.

Services that publish abilities are asked (Ollama, LM Studio, OpenRouter, Mistral). Those that do
not are matched against the model families their documentation lists as accepting images. Anything
else counts as text only, and gets the text that Windows reads from the picture instead.

Asking sends the model name at most, never a question or a picture.
"""
import json
import re
from time import monotonic
from urllib.parse import urlsplit

from services.assistant import call
from services.wire import Trouble

# Documented families for services whose model list says nothing about images.
FAMILIES = {
    "gemini": r"gemini-(?:2\.0|2\.5|3(?:\.\d+)?)-(?:flash|pro)(?:-lite)?(?:-preview)?(?:-[\d-]+)?",
    "openai": r"(?:gpt-(?:4o|4\.1|5)(?:\.\d)?(?:-mini|-nano)?(?:-\d{4}-\d\d-\d\d)?)",
    "anthropic": r"claude-(?:3|(?:opus|sonnet|haiku|fable)-\d)[\w.-]*",
}
# Used for servers on this PC only when they cannot be asked.
NAMED = {
    "lmstudio": r"(?:[\w.-]+/)?(?:qwen[23](?:\.5)?-vl|llava|gemma-3-\d+b)(?:[-:._][\w.:-]+)?",
    "ollama": r"(?:llava|qwen2\.5vl|qwen3-vl|gemma3:(?:4|12|27)b)(?::[\w.-]+)?",
}
ASKED = ("ollama", "lmstudio", "openrouter", "mistral")

known = {}  # bounded per-endpoint capability observations


def cloud_name(model):
    return model.lower().endswith((":cloud", "-cloud"))


def by_name(link, model):
    """@return the answer that needs no request: True, False, or None when only the service knows."""
    if link.base or cloud_name(model):
        return False
    if link.kind in FAMILIES:
        return bool(re.fullmatch(FAMILIES[link.kind], model.lower()))
    return None if link.kind in ASKED else False


def read(link, model, reply):
    """@return True or False from a model list or description, None when it does not say."""
    if link.kind == "ollama":
        abilities = reply.get("capabilities")
        return "vision" in abilities if isinstance(abilities, list) else None
    if not isinstance(reply.get("data"), list):
        return None
    for row in reply["data"]:
        if not isinstance(row, dict) or row.get("id") != model:
            continue
        if link.kind == "lmstudio":
            return row.get("type") == "vlm" if row.get("type") else None
        if link.kind == "openrouter":
            if not isinstance(row.get("architecture"), dict):
                return None
            inputs = row["architecture"].get("input_modalities")
            return "image" in inputs if isinstance(inputs, list) else None
        abilities = row.get("capabilities")
        return abilities["vision"] if isinstance(abilities, dict) and type(abilities.get("vision")) is bool else None
    return None


def ask(link, model, timeout=4):
    """Ask the service. @return True, False or None. Blocks, so call it off the UI thread."""
    service = link.service
    if link.kind in ("ollama", "lmstudio"):
        root = service.base.removesuffix("/v1")
        parts = urlsplit(root)
        if parts.hostname not in ("127.0.0.1", "localhost", "::1"):
            return None
        from dataclasses import replace
        service = replace(service, base=root)
        path, body = ("/api/show", dict(model=model)) if link.kind == "ollama" else ("/api/v0/models", None)
    else:
        path, body = "/models", None
    try:
        with call(service, path, link.key, body, timeout) as reply:
            data = json.loads(reply.read(12 * 1024 ** 2))
        return read(link, model, data) if isinstance(data, dict) else None
    except (Trouble, OSError, ValueError):
        return None


def sees(link, model, probe=ask):
    """@return (whether images may be sent, "service", "family", "name" or "unknown")."""
    key = (link.kind, link.base, model)
    observation = known.get(key)
    if observation and monotonic() < observation[0]:
        return observation[1], "service"
    quick = by_name(link, model)
    if quick is not None:
        return quick, "family" if quick else "unknown"
    said = probe(link, model)
    if type(said) is bool:
        if len(known) >= 128:
            known.pop(next(iter(known)), None)
        known[key] = monotonic() + 300, said
        return said, "service"
    guess = bool(link.kind in NAMED and re.fullmatch(NAMED[link.kind], model.lower()))
    return guess, "name" if guess else "unknown"
