import base64
import hashlib
import json
import os
import tempfile
import threading
import time
import unittest
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, unquote, urlencode, urlsplit
from urllib.request import urlopen

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from services import assistant as service
from services import chatgpt
from services.assistant import SERVICES, Assistant, Link, claude_link
from services.chatgpt import plain, question, raw, signed
from test_assistant import until
from ui.ask import AskPage

# A key pair for this test only, from two well-known primes.
P = 2 ** 1279 - 1
Q = 2 ** 2203 - 1
N, E = P * Q, 65537
D = pow(E, -1, (P - 1) * (Q - 1))
SIZE = (N.bit_length() + 7) // 8


def make(claims, alg="RS256"):
    text = ".".join(plain(json.dumps(part).encode()) for part in (dict(alg=alg, kid="k"), claims))
    tail = bytes.fromhex("3031300d060960864801650304020105000420") + hashlib.sha256(text.encode()).digest()
    block = b"\0\1" + b"\xff" * (SIZE - len(tail) - 3) + b"\0" + tail
    return f"{text}.{plain(pow(int.from_bytes(block, 'big'), D, N).to_bytes(SIZE, 'big'))}"


def number(value):
    return plain(value.to_bytes((value.bit_length() + 7) // 8, "big"))


class OpenAI(BaseHTTPRequestHandler):
    """A small stand-in for OpenAI's sign-in and answers, on this computer."""
    asked, forms, bodies = {}, [], []
    scope, sub, good, refuse, events = chatgpt.SCOPE, "me", "token-1", "", None

    def log_message(self, *_):
        pass

    def reply(self, code, data, kind="application/json"):
        data = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/keys":
            self.reply(200, {"keys": [dict(kty="RSA", kid="k", n=number(N), e=number(E))]})
        elif self.headers["Authorization"] != f"Bearer {OpenAI.good}":
            self.reply(401, {"detail": "no"})
        else:
            self.reply(200, {"models": [dict(slug="hidden", visibility="hide"), dict(slug="gpt-x", visibility="list"),
                                        dict(slug="gpt-y", visibility="list")]})

    def do_POST(self):
        data = self.rfile.read(int(self.headers["Content-Length"])).decode()
        if self.path == "/v1/responses":
            if self.headers["Authorization"] != f"Bearer {OpenAI.good}":
                self.reply(401, {"detail": "no"})
                return
            OpenAI.bodies.append(json.loads(data))
            if self.refuse:
                self.reply(429, {"error": {"code": self.refuse, "message": "secret detail"}})
                return
            rows = self.events or [dict(type="response.created"), dict(type="response.output_text.delta", delta="Hel"),
                                   dict(type="response.output_text.delta", delta="lo"), dict(type="response.completed")]
            self.reply(200, "".join(f"event: x\ndata: {json.dumps(row)}\n\n" for row in rows).encode(), "text/event-stream")
            return
        form = {key: values[0] for key, values in parse_qs(data).items()}
        OpenAI.forms.append((self.path, form))
        if self.path == "/revoke":
            self.reply(200, b"")
        elif form["grant_type"] == "refresh_token" and form["refresh_token"] != "again-1":
            self.reply(400, {"error": "invalid_grant"})
        elif form["grant_type"] == "refresh_token":
            OpenAI.good = "token-2"
            self.reply(200, dict(access_token="token-2", refresh_token="again-2", expires_in=3600))
        else:
            claims = dict(iss=chatgpt.ISSUER, aud=form["client_id"], sub=self.sub, exp=time.time() + 600,
                          nonce=self.asked["nonce"], email="me@example.com")
            self.reply(200, dict(access_token="token-1", refresh_token="again-1", expires_in=3600, scope=self.scope,
                                 id_token=make(claims)))


class ChatGPTTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), OpenAI)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        OpenAI.forms, OpenAI.bodies, OpenAI.asked = [], [], {}
        OpenAI.scope, OpenAI.sub, OpenAI.good, OpenAI.refuse, OpenAI.events = chatgpt.SCOPE, "me", "token-1", "", None
        self.answer = {}                    # what the browser brings back besides the state
        for change in (patch.object(service, "SERVICES", {**SERVICES, "chatgpt": replace(SERVICES["chatgpt"], base=self.base + "/v1")}),
                       patch.object(chatgpt, "TOKEN", self.base + "/token"), patch.object(chatgpt, "KEYS", self.base + "/keys"),
                       patch.object(chatgpt, "REVOKE", self.base + "/revoke"),
                       patch.object(Assistant, "open_page", staticmethod(self.browser))):
            change.start()
            self.addCleanup(change.stop)

    def browser(self, address):
        """Do what a person does on OpenAI's page."""
        OpenAI.asked = ask = {key: values[0] for key, values in parse_qs(urlsplit(address).query).items()}
        back = {"code": "c", "state": ask["state"], "client_id": "oaiapp_1", **self.answer}
        threading.Thread(target=lambda: urlopen(f"{ask['redirect_uri']}?{urlencode(back)}").close(), daemon=True).start()

    def connected(self, path=None):
        bot = Assistant(path, lambda data, decrypt=False: data[::-1])
        bot.connect_to("chatgpt", "")
        self.assertTrue(until(lambda: bot.ready and not bot.checking))
        return bot

    def trouble(self, bot):
        heard = []
        bot.checked.connect(lambda link, text: heard.append(text))
        bot.connect_to("chatgpt", "")
        self.assertTrue(until(lambda: heard))
        return heard[0]

    def ask(self, bot, messages=({"role": "user", "content": "Hi"},)):
        said, ends = [], []
        bot.part.connect(lambda n, text: said.append(text))
        bot.ended.connect(lambda n, text: ends.append(text))
        bot.ask(list(messages))
        self.assertTrue(until(lambda: ends))
        return "".join(said), ends[0]

    def test_sign_in_and_ask(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ai.dat"
            bot = self.connected(path)
            ask, form = OpenAI.asked, OpenAI.forms[0][1]
            self.assertEqual((ask["client_id"], ask["agent_name_hint"], ask["resource"]),
                             ("dynamic_agent_client", "Pacecrest", "https://api.openai.com/v1"))
            self.assertRegex(ask["ext_agent_host_id"], r"^urn:uuid:")
            self.assertRegex(ask["redirect_uri"], r"^http://127\.0\.0\.1:\d+/auth/callback$")
            self.assertEqual(plain(hashlib.sha256(form["code_verifier"].encode()).digest()), ask["code_challenge"])
            self.assertEqual((form["client_id"], form["redirect_uri"]), ("oaiapp_1", ask["redirect_uri"]))
            self.assertEqual(bot.models, ["gpt-x", "gpt-y"])
            self.assertEqual(self.ask(bot, [dict(role="system", content="Be brief"), dict(role="user", content="Hi")]), ("Hello", ""))
            self.assertEqual(OpenAI.bodies[0], dict(model="gpt-x", input=[dict(role="user", content="Hi")], store=False,
                                                    stream=True, instructions="Be brief"))
            again = Assistant(path, lambda data, decrypt=False: data[::-1])     # After a restart.
            self.assertEqual(self.ask(again), ("Hello", ""))
            again.remove(0)
            self.assertTrue(until(lambda: OpenAI.forms[-1][0] == "/revoke"))
            self.assertEqual(OpenAI.forms[-1][1]["token"], "again-1")
            stored = path.read_bytes()[::-1].decode()
            self.assertNotIn("token-1", stored)
            self.assertNotIn("again-1", stored)
            again.connect_to("chatgpt", "")                                     # The same PC and name come back.
            self.assertTrue(until(lambda: again.ready))
            self.assertEqual((OpenAI.asked["client_id"], OpenAI.asked["ext_agent_host_id"]), ("oaiapp_1", ask["ext_agent_host_id"]))
            self.assertNotIn("agent_name_hint", OpenAI.asked)

    def test_tokens_are_renewed(self):
        bot = self.connected()
        bot.account.data["until"] = 0
        self.assertEqual(self.ask(bot), ("Hello", ""))
        self.assertEqual((bot.account.data["access"], bot.account.data["refresh"]), ("token-2", "again-2"))
        OpenAI.good = "other"               # Refused although it should work, and the renewal fails too.
        self.assertIn("Sign in to ChatGPT again", self.ask(bot)[1])
        self.assertFalse(bot.account.signed_in)

    def test_sign_in_that_goes_wrong(self):
        self.answer = {"error": "access_denied"}
        bot = Assistant()
        self.assertIn("did not allow", self.trouble(bot))
        self.answer = {}
        OpenAI.scope = "openid profile email"
        self.assertIn("Plus or Pro", self.trouble(Assistant()))
        OpenAI.scope = chatgpt.SCOPE
        with patch.object(chatgpt, "signed", return_value=False):
            other = Assistant()
            self.assertIn("could not be verified", self.trouble(other))
            self.assertFalse(other.account.signed_in or other.ready)

    def test_other_account_and_cancel(self):
        bot = self.connected()
        OpenAI.sub = "somebody else"
        self.assertIn("different ChatGPT account", self.trouble(bot))
        self.assertNotIn("client", bot.account.data)
        with patch.object(Assistant, "open_page", staticmethod(lambda address: None)):
            quiet, heard = Assistant(), []
            quiet.checked.connect(lambda link, text: heard.append(text))
            quiet.connect_to("chatgpt", "")
            until(lambda: False, 0.4)
            quiet.cancel()
            self.assertTrue(until(lambda: heard))
            self.assertEqual(heard, ["Sign-in cancelled"])

    def test_the_door_opens_only_for_the_right_state(self):
        with chatgpt.Door("right") as door:
            for path, code in (("/auth/callback?state=wrong&code=x", 404), ("/other?state=right", 404),
                               ("/auth/callback?state=right&code=x", 200)):
                got = []

                def visit():
                    try:
                        with urlopen(f"http://127.0.0.1:{door.server_port}{path}") as reply:
                            got.append(reply.status)
                    except HTTPError as error:
                        got.append(error.code)
                        error.close()
                threading.Thread(target=visit, daemon=True).start()
                end = time.monotonic() + 5
                while not got and time.monotonic() < end:
                    door.handle_request()
                self.assertEqual(got, [code])
            self.assertEqual(door.found["code"], "x")

    def test_signatures(self):
        keys = [dict(kty="RSA", kid="k", n=number(N), e=number(E))]
        token = make(dict(sub="me"))
        head, body, mark = token.split(".")
        self.assertTrue(signed(token, keys))
        self.assertFalse(signed(f"{head}.{plain(b'{}')}.{mark}", keys))
        self.assertFalse(signed(make(dict(sub="me"), "none"), keys))
        self.assertFalse(signed(token, []))
        self.assertEqual(raw(plain(b"ab\xff")), b"ab\xff")
        self.assertEqual(base64.urlsafe_b64decode("YQ=="), b"a")

    def test_limits_and_broken_answers(self):
        bot = self.connected()
        OpenAI.refuse = "subscription_sharing_usage_limit_exceeded"
        said, trouble = self.ask(bot)
        self.assertIn("limit of your ChatGPT plan", trouble)
        self.assertNotIn("secret detail", trouble)
        OpenAI.refuse = ""
        bot.wake(bot.links[0].id)
        OpenAI.events = [dict(type="response.output_text.delta", delta="Half")]     # Ends without completed.
        self.assertEqual(self.ask(bot), ("Half", "The answer broke off. Ask again for the rest."))
        self.assertNotIn("instructions", question("m", [dict(role="user", content="x")]))

    def test_claude_app(self):
        address, fits = claude_link("a & b?\n\u00e9")
        self.assertEqual((unquote(address), fits), ("claude://claude.ai/new?q=a & b?\n\u00e9", 8))
        address, fits = claude_link("\u65e5" * 12000)
        self.assertTrue(len(address) < 26000 and 0 < fits < 12000)
        opened = []
        with patch("ui.ask.has_claude", return_value=True), patch("ui.connect.has_claude", return_value=True), \
                patch("ui.ask.QDesktopServices.openUrl", side_effect=lambda url: opened.append(url.toEncoded().data()) or True):
            bot = Assistant()
            page = AskPage(bot)
            self.assertEqual(page.chip.text(), "Connect an AI")
            page.open_panel(page.form)
            page.form.use_claude()
            self.assertEqual((page.panel, page.chip.text()), (None, "Claude app"))
            page.box.setText("100% sure & #1?")
            page.send()
            self.assertEqual(opened, [b"claude://claude.ai/new?q=100%25%20sure%20%26%20%231%3F"])
            self.assertEqual((page.box.text(), page.number, page.talk), ("", 0, []))
            self.assertIn("Press Enter there", page.news)
        with patch("ui.ask.has_claude", return_value=False):
            page.put("Hello")
            self.assertEqual((page.box.text(), "did not open" in page.trouble), ("Hello", True))


if __name__ == "__main__":
    unittest.main()
