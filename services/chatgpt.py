"""Signs in with ChatGPT, so that a person can use their own ChatGPT plan in Pacecrest.

This is the way OpenAI describes for open-source apps that run on the person's own PC:
https://developers.openai.com/siwc/token-sharing-open-source
The sign-in happens in the browser, on OpenAI's page. Pacecrest never sees the password. It
receives tokens, which are stored encrypted together with the other AI settings.
"""
import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, build_opener

from services.wire import Stay, Trouble

ISSUER = "https://auth.openai.com"
AUTHORIZE = ISSUER + "/api/accounts/authorize"
TOKEN = ISSUER + "/api/accounts/oauth/token"
REVOKE = ISSUER + "/api/accounts/oauth/revoke"
KEYS = ISSUER + "/.well-known/jwks.json"
RESOURCE = "https://api.openai.com/v1"
USAGE = "https://chatgpt.com/settings/usage"
PLAN = "chatgpt.tokens.use.direct"          # permission to use the plan
SCOPE = f"openid profile email offline_access resource.invoke {PLAN}"
NEW = "dynamic_agent_client"                # name for the first sign-in, before OpenAI hands out an own one
PATIENCE = 300                              # seconds a person has to sign in
EARLY = 120                                 # seconds before its end that a token is renewed
OVER = {"invalid_grant", "invalid_refresh_token", "token_expired", "refresh_token_expired",
        "refresh_token_invalidated", "refresh_token_reused"}
AGAIN = "Sign in to ChatGPT again, under Connections"
PAGE = """<!doctype html><meta charset="utf-8"><title>Pacecrest</title>
<body style="font:18px 'Segoe UI',sans-serif;display:grid;place-items:center;height:90vh;background:#15171f;color:#eef0f6">
<p>%s</p>"""


def plain(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def raw(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def send(url, fields=None):
    """Post a form, or read when there is none. @return the JSON of the reply, {} when it is empty."""
    data = urlencode(fields).encode() if fields is not None else None
    with build_opener(Stay).open(Request(url, data, {"User-Agent": "Pacecrest"}), timeout=20) as reply:
        return json.loads(reply.read(1024 ** 2) or b"{}")


def code_of(error):
    """@return the short name of what went wrong in an HTTP error, or ""."""
    try:
        body = json.loads(error.read(20000))
        found = body.get("error")
        return str((found.get("code") if isinstance(found, dict) else found) or body.get("code") or "")
    except (OSError, ValueError, AttributeError):
        return ""
    finally:
        error.close()


def signed(token, keys):
    """Check the RS256 signature of a token. @return whether one of the keys made it."""
    head, body, mark = token.split(".")
    about = json.loads(raw(head))
    if about.get("alg") != "RS256":
        return False
    digest = hashlib.sha256(f"{head}.{body}".encode()).digest()
    for key in keys:
        if key.get("kty") != "RSA" or key.get("kid") != about.get("kid"):
            continue
        n, e = (int.from_bytes(raw(key[part]), "big") for part in "ne")
        size, sign = (n.bit_length() + 7) // 8, raw(mark)
        if size < 256 or len(sign) != size:
            continue
        # PKCS #1 v1.5: the whole block is known beforehand, so compare all of it.
        tail = bytes.fromhex("3031300d060960864801650304020105000420") + digest
        block = b"\0\1" + b"\xff" * (size - len(tail) - 3) + b"\0" + tail
        if hmac.compare_digest(pow(int.from_bytes(sign, "big"), e, n).to_bytes(size, "big"), block):
            return True
    return False


def who(token, client, nonce):
    """Read an ID token after checking it. @return its claims. Raises Trouble when it is not genuine."""
    try:
        claims = json.loads(raw(token.split(".")[1]))
        aud = claims["aud"] if isinstance(claims["aud"], list) else [claims["aud"]]
        good = (claims["iss"] == ISSUER and aud == [client] and claims["exp"] > time.time() - 60 and claims["sub"]
                and hmac.compare_digest(str(claims["nonce"]), nonce) and signed(token, send(KEYS)["keys"]))
    except (URLError, OSError):
        raise Trouble("ChatGPT did not answer. Check your internet connection.", "busy") from None
    except (ValueError, KeyError, TypeError, IndexError, AttributeError):
        good = False
    if not good:
        raise Trouble("The sign-in could not be verified. Try again.")
    return claims


class Door(HTTPServer):
    """Waits on this PC for the browser to come back from OpenAI's page."""
    timeout = 0.3

    def __init__(self, state):
        self.state, self.found = state, None
        super().__init__(("127.0.0.1", 0), Visit)

    @property
    def address(self):
        return f"http://127.0.0.1:{self.server_port}/auth/callback"

    def handle_error(self, *_):
        pass                                # A browser that hangs up is no trouble.


class Visit(BaseHTTPRequestHandler):
    timeout = 3

    def log_message(self, *_):
        pass                                # The address holds a one-time code.

    def do_GET(self):
        parts = urlsplit(self.path)
        found = {key: values[0] for key, values in parse_qs(parts.query).items()}
        good = (parts.path == "/auth/callback" and self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"
                and hmac.compare_digest(found.get("state", "").encode(), self.server.state.encode()))
        if good and not self.server.found:
            self.server.found = found
        text = (("Pacecrest was not connected." if "error" in found else "Almost done. You can go back to Pacecrest now.")
                if good else "Nothing here.")
        page = (PAGE % text).encode()
        self.send_response(200 if good else 404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(page)


class Account:
    """One ChatGPT account. The tokens change often, so keep() is called after every change."""

    def __init__(self, data=None, keep=lambda: None):
        self.data = {str(key): value for key, value in data.items()} if isinstance(data, dict) else {}
        self.keep = keep
        self.lock = threading.RLock()       # A renewed token replaces the old one, so only one may ask.
        self.cancelled = threading.Event()

    @property
    def signed_in(self):
        return bool(self.data.get("refresh"))

    def sign_in(self, browse):
        """Let the person sign in. Run it in the background. @param browse opens an address in the browser."""
        self.cancelled.clear()
        with self.lock:
            self.data.setdefault("host", uuid.uuid4().urn)
            self.keep()                     # OpenAI wants the same name for this PC every time.
            old = str(self.data.get("client") or "")
            host, mail = self.data["host"], self.data.get("mail")
        state, nonce, proof = (secrets.token_urlsafe(48) for _ in range(3))
        with Door(state) as door:
            ask = dict(client_id=old or NEW, ext_agent_host_id=host, response_type="code", redirect_uri=door.address,
                       scope=SCOPE, resource=RESOURCE, state=state, nonce=nonce, code_challenge_method="S256",
                       code_challenge=plain(hashlib.sha256(proof.encode()).digest()))
            if not old:
                ask["agent_name_hint"] = "Pacecrest"
            elif mail:
                ask["login_hint"] = mail
            browse(f"{AUTHORIZE}?{urlencode(ask)}")
            end = time.monotonic() + PATIENCE
            while not door.found and not self.cancelled.is_set() and time.monotonic() < end:
                door.handle_request()
            found, address = door.found, door.address
        if not found:
            self.forget()                   # The saved name may be what failed, so the next try starts afresh.
            raise Trouble("Sign-in cancelled" if self.cancelled.is_set() else "The sign-in took too long. Try again.")
        if "error" in found or not found.get("code"):
            raise Trouble("You did not allow it, so nothing was connected" if found.get("error") == "access_denied"
                          else "ChatGPT did not finish the sign-in. Try again.")
        client = found.get("client_id") or old
        if not client or client == NEW or (old and client != old):
            self.forget()
            raise Trouble("ChatGPT did not finish the sign-in. Try again.")
        try:
            reply = send(TOKEN, dict(grant_type="authorization_code", client_id=client, code=found["code"],
                                     code_verifier=proof, redirect_uri=address, resource=RESOURCE))
        except HTTPError as error:
            if code_of(error) == "invalid_client":
                self.forget()
            raise Trouble("ChatGPT did not accept the sign-in. Try again.") from None
        except (URLError, OSError, ValueError):
            raise Trouble("ChatGPT did not answer. Check your internet connection.", "busy") from None
        claims = who(str(reply.get("id_token", "")), client, nonce)
        if old and self.data.get("sub") not in (None, claims["sub"]):
            self.forget()
            raise Trouble("That is a different ChatGPT account. Continue once more to use it.")
        if PLAN not in str(reply.get("scope") or found.get("scope", "")).split():
            with self.lock:
                self.data.update(client=client, sub=claims["sub"])
                self.keep()
            raise Trouble("Pacecrest may not use your ChatGPT plan yet. Continue again and allow it. It needs Plus or Pro.")
        with self.lock:
            self.data.update(client=client, sub=claims["sub"], mail=str(claims.get("email") or ""))
            self.take(reply)

    def forget(self):
        """Start afresh at the next sign-in, without an account."""
        with self.lock:
            self.data = {"host": self.data["host"]} if "host" in self.data else {}
            self.keep()

    def take(self, reply):
        """Keep new tokens, all at once."""
        try:
            self.data.update(access=str(reply["access_token"]), until=time.time() + float(reply.get("expires_in") or 600),
                             refresh=str(reply.get("refresh_token") or self.data.get("refresh") or ""))
        except (KeyError, TypeError, ValueError):
            raise Trouble("ChatGPT sent an answer that could not be read. Try again.") from None
        self.keep()

    def token(self, stale=""):
        """@return a token that works now. @param stale one that was just refused."""
        with self.lock:
            now = self.data.get("access")
            if now and now != stale and self.data.get("until", 0) - EARLY > time.time():
                return now
            if not self.signed_in:
                raise Trouble(AGAIN, "key")
            try:
                self.take(send(TOKEN, dict(grant_type="refresh_token", client_id=self.data["client"],
                                           refresh_token=self.data["refresh"], resource=RESOURCE)))
            except HTTPError as error:
                if code_of(error) in OVER:
                    self.clear()
                    raise Trouble(AGAIN, "key") from None
                raise Trouble("ChatGPT could not renew your sign-in. Try again soon.", "busy") from None
            except (URLError, OSError, ValueError):
                raise Trouble("ChatGPT did not answer. Check your internet connection.", "busy") from None
            return self.data["access"]

    def clear(self):
        """Drop the tokens. The name OpenAI gave this PC stays, for the next sign-in."""
        with self.lock:
            for name in ("access", "refresh", "until"):
                self.data.pop(name, None)
            self.keep()

    def sign_out(self):
        """End the session here at once, and at OpenAI in the background. @return a thread with ok set at its end."""
        with self.lock:
            token, client = self.data.get("refresh"), self.data.get("client")
            self.clear()

        def run():
            me = threading.current_thread()
            for wait in (0, 2, 5):
                time.sleep(wait)
                try:
                    send(REVOKE, dict(token=token, token_type_hint="refresh_token", client_id=client))
                    me.ok = True
                    return
                except HTTPError as error:
                    error.close()
                    if error.code < 500:
                        return
                except ValueError:          # Any text in a good answer is fine.
                    me.ok = True
                    return
                except (URLError, OSError):
                    pass
        thread = threading.Thread(target=run, daemon=True)
        thread.ok = not token
        if token:
            thread.start()
        return thread


# Answers

def question(model, messages):
    """Turn a conversation into the form that a ChatGPT plan accepts."""
    rules = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    body = dict(model=model, input=[dict(role=m["role"], content=m["content"]) for m in messages if m["role"] != "system"],
                store=False, stream=True)
    return {**body, "instructions": rules} if rules else body


def trouble_for(code, status=0):
    """Turn an error of OpenAI into words. @param code its short name, or ""."""
    if code == "subscription_sharing_usage_limit_exceeded":
        return Trouble("You reached the limit of your ChatGPT plan, or the limit you set for Pacecrest. "
                       "See Manage usage under Connections", "limit", 900)
    if code == "subscription_sharing_user_not_eligible":
        return Trouble("Your ChatGPT account cannot be used in other apps. This needs ChatGPT Plus or Pro", "limit", 3600)
    if code in ("subscription_sharing_usage_unavailable", "subscription_sharing_user_unavailable") or status >= 500:
        return Trouble("ChatGPT is overloaded right now. Your sign-in is fine", "busy")
    if code == "subscription_sharing_unsupported_capability" or status == 404:
        return Trouble("ChatGPT cannot use this model here. Choose another one", "model")
    if status == 401:
        return Trouble(AGAIN, "key")
    if status == 429:
        return Trouble("ChatGPT says your limit is reached", "limit", 60)
    if status == 403:
        return Trouble("ChatGPT does not allow this for your account or your country", "limit", 3600)
    return Trouble(f"ChatGPT refused the request ({status})" if status else "The model stopped with an error", "other")


def parts(lines):
    """Read a streamed reply. @return the text as it arrives. Raises Trouble unless it ends well."""
    for line in lines:
        line = line.decode("utf-8", "replace").strip()
        if not line.startswith("data:"):
            continue
        try:
            row = json.loads(line[5:])
        except ValueError:
            continue
        if not isinstance(row, dict):
            continue
        kind = row.get("type")
        if kind == "response.output_text.delta" and isinstance(row.get("delta"), str):
            yield row["delta"]
        elif kind == "response.completed":
            return
        elif kind in ("response.failed", "error"):
            error = (row.get("response") or {}).get("error") if kind == "response.failed" else row.get("error") or row
            raise trouble_for(str((error or {}).get("code") or ""))
        elif kind == "response.incomplete":
            raise Trouble("The answer stopped early", "other")
    raise Trouble("The connection broke off. Try again.", "busy")
