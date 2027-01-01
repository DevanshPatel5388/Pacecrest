"""Speaking instead of typing."""
import array
import json
import math
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from pacecrest import Pacecrest, style
from services import voice as speech
from services.assistant import SERVICES, Assistant, Link, Trouble
from services.voice import RATE, Converted, Voice, as_wave, loudness, tidy
from ui.physics import clock


def tone(seconds, power, rate=RATE):
    return array.array("h", (int(power * math.sin(i * .2)) for i in range(int(seconds * rate)))).tobytes()


class SoundTests(unittest.TestCase):
    def test_loudness_and_tidy(self):
        self.assertEqual(loudness(b""), 0)
        self.assertAlmostEqual(loudness(tone(1, 10000)), 7071, delta=80)
        self.assertEqual(tidy(" Hello there.\n [MUSIC]\n(coughs)\n  General. "), "Hello there. General.")
        self.assertEqual(tidy("[nothing]"), "")
        self.assertEqual(tidy("Call Sam (the new one) today"), "Call Sam (the new one) today")

    def test_other_formats_are_converted(self):
        whole = array.array("f")
        for i in range(48000):
            whole.extend((math.sin(i * .02) * .5, 0.0))         # Two channels, 48000 a second.
        raw = whole.tobytes()
        for piece in (len(raw), 4001, 1000):
            change = Converted("f", 2, 48000)
            out = b"".join(change.take(raw[at:at + piece]) for at in range(0, len(raw), piece))
            self.assertAlmostEqual(len(out) / 2, RATE, delta=3)
            self.assertAlmostEqual(loudness(out), .5 * 32767 / math.sqrt(2), delta=200)
        change = Converted("h", 1, 44100)
        out = b"".join(change.take(tone(1, 8000, 44100)[at:at + 882]) for at in range(0, 88200, 882))
        self.assertAlmostEqual(len(out) / 2, RATE, delta=3)


class Ears(BaseHTTPRequestHandler):
    """Plays the AI services."""
    seen, status = [], 200

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        Ears.seen.append((self.path, self.headers["Content-Type"], body))
        if self.path.endswith("/audio/transcriptions"):
            out, kind = json.dumps(dict(text=" Hello from there. ")).encode(), "application/json"
        else:
            out = b'data: {"choices":[{"delta":{"content":"Bonjour"}}]}\n\ndata: [DONE]\n\n'
            kind = "text/event-stream"
        self.send_response(Ears.status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *_):
        pass


class VoiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyleSheet(style())
        cls.server = HTTPServer(("127.0.0.1", 0), Ears)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.v = Pacecrest()
        self.v.notch.click()
        clock.settle()
        self.voice = self.v.voice
        self.voice.ear.start = lambda: True
        self.asked = []

    def tearDown(self):
        self.v.notch.close()
        self.voice.stop()
        self.v.deleteLater()
        self.app.processEvents()

    def ready(self):
        """Pretend that a service can write, and keep what it gets."""
        self.v.assistant.links = [Link("groq", "k" * 20, "m", ["m"])]
        self.v.assistant.changed.emit()
        self.voice.set_with_ai(True)
        self.voice.write = lambda raw: (setattr(self.voice, "writing", True), self.asked.append(raw))

    def say(self, text):
        self.voice.take(self.voice.number, text, "")

    def test_first_click_leads_to_the_choice(self):
        self.v.open_page("Notes")
        self.v.mic.click()
        self.assertEqual((self.v.tabs.name, self.voice.listening), ("Settings", False))
        self.assertTrue(self.v.options.groups["Voice"].isChecked())

    def test_a_question_ends_after_a_silence(self):
        self.ready()
        self.voice.toggle("Ask")
        for _ in range(30):
            self.voice.hear(tone(.1, 20))
        self.assertTrue(self.voice.listening)       # Nobody spoke yet.
        for _ in range(10):
            self.voice.hear(tone(.1, 9000))
        for _ in range(17):
            self.voice.hear(tone(.1, 20))
        self.assertTrue(self.voice.listening)
        for _ in range(3):
            self.voice.hear(tone(.1, 20))
        self.assertEqual((self.voice.listening, self.voice.writing, len(self.asked)), (False, True, 1))
        with patch.object(self.v.assistant, "ask", return_value=5) as ask:
            self.say("How warm is it?")
        build = ask.call_args[0][0]
        self.assertEqual(build(*self.v.assistant.chosen())[-1]["content"], "How warm is it?")
        self.assertFalse(self.voice.writing)

    def test_silence_is_not_sent(self):
        self.ready()
        self.voice.toggle("Ask")
        for _ in range(90):
            self.voice.hear(tone(.1, 20))
        self.assertEqual((self.voice.listening, self.asked), (False, []))
        self.assertIn("heard nothing", self.v.status.text())

    def test_the_question_can_wait_for_enter(self):
        self.ready()
        self.v.options.speak_send.setChecked(False)
        self.v.open_page("Ask")
        self.voice.asked_by, self.voice.writing = "Ask", True
        with patch.object(self.v.assistant, "ask") as ask:
            self.say("How warm is it?")
        self.assertEqual((self.v.ask.box.text(), ask.called), ("How warm is it?", False))

    def test_a_note_waits_and_goes_to_its_own_page(self):
        self.ready()
        v = self.v
        first = v.notes.put("", "Groceries:")
        v.open_page("Notes")
        v.note_page.open(first)
        v.note_page.paper.moveCursor(v.note_page.paper.textCursor().MoveOperation.End)
        v.mic.click()
        self.assertTrue(self.voice.patient)
        self.voice.hear(tone(1, 9000))
        for _ in range(100):
            self.voice.hear(tone(.1, 20))
        self.assertTrue(self.voice.listening)
        v.mic.click()
        self.say("milk and bread")
        self.assertEqual(v.notes.get(first).text, "Groceries: milk and bread")
        v.mic.click()
        self.voice.hear(tone(1, 9000))
        v.note_page.start()                         # Another note is opened before the words come.
        v.note_page.paper.setPlainText("Other")
        v.mic.click()
        self.say("and tea")
        self.assertEqual(v.notes.get(first).text, "Groceries: milk and bread and tea")
        self.assertEqual(v.note_page.paper.toPlainText(), "Other")

    def test_shortcut_speaks_a_new_note_and_closing_keeps_it(self):
        self.ready()
        v = self.v
        v.speak_note()
        self.assertEqual((v.tabs.name, self.voice.listening, v.note_page.key), ("Notes", True, ""))
        self.voice.hear(tone(1, 9000))
        v.notch.collapse()
        self.assertEqual((self.voice.listening, len(self.asked)), (False, 1))
        self.say("Call the dentist")
        self.assertEqual(v.notes.rows[0].text, "Call the dentist")

    def test_translation_starts_by_itself(self):
        self.ready()
        self.voice.asked_by, self.voice.writing = "Translate", True
        with patch.object(self.v.assistant, "ask", return_value=3) as ask:
            self.say("O\u00f9 est la gare ?")
        self.assertIn("O\u00f9 est la gare ?", ask.call_args[0][0][0]["content"])

    def test_services_get_what_they_expect(self):
        base = f"http://127.0.0.1:{self.server.server_port}/v1"
        bot, sound = Assistant(), as_wave(tone(1, 3000))
        for kind in ("groq", "mistral", "openai", "gemini"):
            Ears.seen.clear()
            with patch.dict(SERVICES, {kind: speech_service(kind, base)}):
                text = bot.listen(sound, "fr", [Link(kind, "secret-key", "chat-model", ["chat-model"])])
            path, form, body = Ears.seen[0]
            if kind == "gemini":
                self.assertEqual((text, path), ("Bonjour", "/v1/chat/completions"))
                part = json.loads(body)["messages"][0]["content"][1]
                self.assertEqual((part["type"], part["input_audio"]["format"]), ("input_audio", "wav"))
            else:
                self.assertEqual((text.strip(), path), ("Hello from there.", "/v1/audio/transcriptions"))
                self.assertTrue(form.startswith("multipart/form-data; boundary="))
                self.assertIn(sound, body)
                self.assertIn(b'name="language"\r\n\r\nfr\r\n', body)
                self.assertNotIn(b"secret-key", body)
        Ears.status = 401
        try:
            with patch.dict(SERVICES, {"groq": speech_service("groq", base)}), self.assertRaises(Trouble):
                bot.listen(sound, "", [Link("groq", "secret-key", "m", ["m"])])
        finally:
            Ears.status = 200

    def test_download_is_checked(self):
        with TemporaryDirectory() as tmp:
            good, bad = b"model" * 1000, Path(tmp) / "model.bin"
            bad.write_bytes(good)
            voice = Voice(Path(tmp), Assistant())
            for sha, works in (("0" * 40, False), (speech.hashlib.sha1(good).hexdigest(), True)):
                with patch.object(speech, "MODEL", bad.as_uri()), patch.object(speech, "MODEL_SHA", sha):
                    voice.load()
                    for _ in range(100):
                        if not voice.loading:
                            break
                        QTest.qWait(20)
                self.assertEqual((voice.loading, voice.has_model), (False, works))
                self.assertFalse((voice.folder / "download.part").exists())
            voice.forget_model()
            self.assertFalse(voice.has_model)

    @unittest.skipIf(os.name == "nt", "Uses a small script as the reader")
    def test_reader_on_this_pc(self):
        with TemporaryDirectory() as tmp:
            script = Path(tmp) / "reader"
            script.write_text('#!/bin/sh\n[ -f said.wav ] && echo " [MUSIC]" && echo " Hello $6"\n')
            script.chmod(0o755)
            voice = Voice(Path(tmp), Assistant())
            voice.folder.mkdir()
            voice.model.write_bytes(b"x")
            voice.engine, voice.ear.start, voice.tongue = script, lambda: True, "fr"
            heard, said = [], []
            voice.heard.connect(lambda who, text: heard.append((who, text)))
            voice.said.connect(said.append)
            for good in (True, False):
                voice.toggle("Notes", True)
                voice.hear(tone(1, 9000))
                voice.finish()
                for _ in range(200):
                    if not voice.writing:
                        break
                    QTest.qWait(20)
                self.assertFalse((voice.folder / "said.wav").exists())
                script.write_text("#!/bin/sh\nexit 3\n")
            self.assertEqual(heard, [("Notes", "Hello fr")])
            self.assertIn("could not write it down", said[-1])


def speech_service(kind, base):
    from dataclasses import replace
    return replace(SERVICES[kind], base=base)


if __name__ == "__main__":
    unittest.main()
