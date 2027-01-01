"""Readable names for the technical names of AI models."""
import re

WORDS = {"gpt": "GPT", "oss": "OSS", "llama": "Llama", "ai": "AI", "it": "IT", "vl": "VL", "glm": "GLM",
         "deepseek": "DeepSeek", "openai": "OpenAI", "qwen": "Qwen"}


def friendly(kind, model):
    """@return a name for people. The technical one stays in tooltips."""
    if kind == "qwen":
        return re.sub(r"^Qwen(?=\d)", "Qwen ", model)
    if model == "openrouter/free":
        return "Best free model"
    if model == "chat-latest":
        return "ChatGPT, latest"
    name = model.rsplit("/", 1)[-1]
    free = name.endswith(":free")
    name = name.removesuffix(":free")
    name, _, tag = name.partition(":")
    name = re.sub(r"-(\d{8}|\d{4}-\d{2}-\d{2})$", "", name)
    parts = []
    for part in re.split(r"[-_ ]+", name) + ([] if tag in ("", "latest") else [tag]):
        if not part:
            continue
        if parts and part.isdigit() and len(part) <= 2 and re.fullmatch(r"[\d.]+", parts[-1]):
            parts[-1] += "." + part             # claude-sonnet-4-5 is version 4.5
        elif part.lower() in WORDS:
            parts.append(WORDS[part.lower()])
        elif re.fullmatch(r"\d+(\.\d+)?[bkm]", part, re.I):
            parts.append(part.upper())
        else:
            parts.append(part if re.match(r"[a-z]?\d", part) else part[:1].upper() + part[1:])
    if len(parts) > 1 and parts[0] == "GPT":    # GPT-5 mini, GPT-OSS 120B
        parts = [f"GPT-{parts[1]}", *(p.lower() if p in ("Mini", "Nano", "Pro", "Turbo") else p for p in parts[2:])]
    text = " ".join(parts) or model
    return text + " (free)" if free else text
