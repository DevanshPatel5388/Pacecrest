"""What of a conversation goes along with a question, and to whom."""
from services.assistant import local
from services.wire import Trouble

PAIRS = 6               # earlier questions with their answers that are sent along, at most
LOCAL_ROOM = 6000       # tokens of Qwen's 8192 that the question and earlier messages may fill


def here(link, model=""):
    """@return whether a question for this link stays on this PC."""
    if link.kind == "qwen":
        return True
    # Ollama also lists models that run on its own servers, marked as cloud.
    return local(link.service.base) and not (model or link.model).endswith(("-cloud", ":cloud"))


def weigh(text):
    """A careful guess of the tokens of a text: one for three bytes."""
    return len(text.encode("utf-8", "replace")) // 3 + 8


def pairs(talk):
    """@return the conversation as lists of one question and what answered it."""
    found = []
    for message in talk:
        if message["role"] == "user" or not found:
            found.append([message])
        else:
            found[-1].append(message)
    return found


def kept_here(talk):
    """@return whether any of these messages stayed on this PC."""
    return any(message.get("here") for message in talk)


def build(system, talk, question, link, model, share_local=False):
    """Put a request together.

    @param talk the earlier messages. @param question the new one, as text.
    @param share_local the person allowed messages that stayed on this PC to go to this link.
    @return (messages, how many earlier questions were left out to fit).
    """
    stays = here(link, model)
    earlier = [pair for pair in pairs(talk) if stays or share_local or not kept_here(pair)][-PAIRS:]
    new = dict(role="user", content=question)
    left = 0
    if link.kind == "qwen":
        room = LOCAL_ROOM - weigh(system) - weigh(question)
        if room < 0:
            raise Trouble(f"This is too long for {model}. Shorten it, or choose another AI.", "long")
        while earlier and sum(weigh(m["content"]) for pair in earlier for m in pair) > room:
            earlier.pop(0)
            left += 1
    body = [dict(role=m["role"], content=m["content"]) for pair in earlier for m in pair if m["content"]]
    return [dict(role="system", content=system), *body, new], left
