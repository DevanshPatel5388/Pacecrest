"""Qwen on this PC, with a fake engine that speaks like llama-server."""
import hashlib
import io
import sys
import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

from services import local
from services.assistant import Assistant, Link

SERVER = '''
import json, os, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
port = int(sys.argv[sys.argv.index("--port") + 1])
class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def reply(self, code, body):
        self.send_response(code); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        self.reply(200, b'{"status": "ok"}')
    def do_POST(self):
        asked = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        good = self.headers["Authorization"] == "Bearer " + os.environ["LLAMA_API_KEY"]
        if not good or asked["chat_template_kwargs"] != {"enable_thinking": False}:
            return self.reply(401, b"")
        self.reply(200, b'data: {"choices": [{"delta": {"content": "Paris"}}]}\\n\\ndata: [DONE]\\n\\n')
HTTPServer(("127.0.0.1", port), Fake).serve_forever()
'''
app = QApplication.instance() or QApplication([])


def until(done, seconds=20):
    end = time.time() + seconds
    while time.time() < end and not done():
        app.processEvents()
        time.sleep(.02)
    return done()


class Fake(local.Engine):
    """Runs the fake server with Python instead of llama-server."""

    def command(self, name, port):
        return [sys.executable, str(self.engine), "--port", str(port)]


class LocalTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        (self.folder / "server.py").write_text(SERVER)
        self.engine = Fake(self.folder / "models", self.folder / "server.py")
        self.addCleanup(self.engine.stop)
        self.engine.folder.mkdir()

    def put(self, name):
        self.engine.path(name).write_bytes(b"model")

    def ask(self, bot):
        said, ended = [], []
        bot.part.connect(lambda n, text: said.append(text))
        bot.ended.connect(lambda n, trouble: ended.append(trouble))
        bot.ask([dict(role="user", content="Capital of France?")])
        self.assertTrue(until(lambda: ended))
        return "".join(said), ended[0]

    def test_model_for_the_memory(self):
        self.assertEqual([local.suggest(ram) for ram in (4, 6, 8, 12, 16, 64, 0)],
                         ["Qwen3.5 0.8B", "Qwen3.5 2B", "Qwen3.5 4B", "Qwen3.5 4B", "Qwen3.5 9B", "Qwen3.5 9B",
                          "Qwen3.5 2B"])
        for model in local.MODELS.values():
            self.assertEqual(len(model.sha256), 64)
            self.assertTrue(model.address.endswith(model.file))

    def test_answers_on_this_pc_and_keeps_running(self):
        self.put("Qwen3.5 2B")
        bot = Assistant(engine=self.engine)
        bot.use_local("Qwen3.5 2B")
        self.assertEqual(self.ask(bot), ("Paris", ""))
        first = self.engine.process
        self.assertEqual(self.ask(bot), ("Paris", ""))
        self.assertIs(self.engine.process, first)
        self.engine.last -= local.IDLE + 1
        self.engine.rest()
        self.assertIsNone(self.engine.process)
        self.assertIsNotNone(first.poll())

    def test_offline_goes_to_qwen_and_qwen_is_not_passed_on(self):
        self.put("Qwen3.5 2B")
        bot = Assistant(engine=self.engine)
        bot.links = [Link("groq", "k" * 20, "llama", ["llama"])]
        bot.use_local("Qwen3.5 2B")
        bot.pass_on = bot.cloud = True
        with patch.object(local, "online", return_value=False):
            self.assertEqual(bot.plan()[0][0].kind, "qwen")
            self.assertEqual(self.ask(bot), ("Paris", ""))
        with patch.object(local, "online", return_value=True):
            self.assertEqual(bot.plan()[0][0].kind, "groq")
            bot.use(("qwen", ""))
            self.assertEqual([link.kind for link, _ in bot.plan()], ["qwen"])

    def test_delete_and_download(self):
        data = b"x" * 5000
        model = replace(local.MODELS["Qwen3.5 0.8B"], size=len(data), sha256=hashlib.sha256(data).hexdigest())

        class Reply(io.BytesIO):
            status = 206

        def serve(request, timeout):
            start = int(request.headers.get("Range", "bytes=0-")[6:-1])
            return Reply(data[start:])
        said = []
        self.engine.progress.connect(lambda *news: said.append(news))
        (self.engine.folder / (model.file + ".part")).write_bytes(data[:2000])     # Paused earlier.
        with patch.dict(local.MODELS, {model.name: model}), patch.object(local, "urlopen", serve):
            self.engine.download(model.name)
            self.assertTrue(until(lambda: said and said[-1][1] in (100, -1)))
            self.assertEqual(said[-1], (model.name, 100, ""))
            bot = Assistant(engine=self.engine)
            bot.use_local(model.name)
            bot.delete_local(model.name)
            self.assertEqual((bot.links, self.engine.has(model.name)), ([], False))


if __name__ == "__main__":
    unittest.main()
