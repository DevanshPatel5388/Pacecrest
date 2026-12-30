"""What every request to an AI service shares."""
from urllib.request import HTTPRedirectHandler


class Stay(HTTPRedirectHandler):
    """Never follow a redirect: the key must reach no other address."""

    def redirect_request(self, *_):
        return None


class Trouble(Exception):
    """Something to tell the person, in their words.

    why is busy, limit, key, model or other, and says whether another try makes sense.
    """

    def __init__(self, text, why="other", wait=0):
        super().__init__(text)
        self.why, self.wait = why, wait
