"""The link with a phone, tried with a real connection inside this computer."""
import http.client
import json
import os
import socket
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote, urlsplit

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from services import firewall, phone
from services.phone import PhoneLink, device_of, safe_name

IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 19_0 like Mac OS X)"


def until(good, seconds=5):
    end = time.monotonic() + seconds
    while not good() and time.monotonic() < end:
        QTest.qWait(10)
    return good()


class PhoneTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        box = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(box.cleanup)
        self.box = Path(box.name)
        change = patch.object(phone, "PORT", 0)
        change.start()
        self.addCleanup(change.stop)
        self.link = PhoneLink(folder=lambda: self.box / "in")
        self.assertTrue(self.link.start("127.0.0.1"))
        self.addCleanup(self.link.stop)

    def pair(self, keep=phone.SHORT):
        """The phone opens the page, and the person says yes on the PC."""
        self.assertEqual(self.call()[0], 200)
        self.link.allow(keep)

    def call(self, path="", data=None, address="127.0.0.1", key=None, headers=None):
        """@return (status, body, headers) of one request, as the phone would make it."""
        port = urlsplit(self.link.url).port if self.link.server else self.port
        line = http.client.HTTPConnection("127.0.0.1", port, timeout=5, source_address=(address, 0))
        try:
            line.request("GET" if data is None else "POST", f"/{key or self.link.token}/{path}", data,
                         {"User-Agent": IPHONE, **(headers or {})})
            reply = line.getresponse()
            return reply.status, reply.read(), reply.headers
        finally:
            line.close()

    def test_only_one_device_with_the_key(self):
        self.assertEqual(self.call(key="wrong")[0], 404)
        self.assertEqual(self.link.guest, "")
        code, page, headers = self.call()
        self.assertEqual(code, 200)
        self.assertIn(b"Photos and videos", page)
        self.assertIn("default-src 'none'", headers["Content-Security-Policy"])
        self.link.allow()
        self.assertEqual(self.call("state")[0], 200)
        self.assertTrue(until(lambda: self.link.here))
        self.assertEqual(self.link.device, "iPhone")
        try:
            self.assertEqual(self.call("state", address="127.0.0.2")[0], 403)
        except OSError:
            pass                # This system has only one local address.
        old = self.link.token
        self.link.start("127.0.0.1")
        self.assertNotEqual(old, self.link.token)
        self.assertEqual(self.call(key=old)[0], 404)

    def test_nothing_without_a_yes(self):
        asked = []
        self.link.asks.connect(lambda: asked.append(self.link.asker))
        self.link.offer_text("private")
        self.assertEqual(self.call()[0], 200)               # The page, which holds nothing.
        for path, data in (("state", None), ("state", None), ("text", b"x"), ("upload?name=a.txt", b"x"), ("bye", b"")):
            status, body, _ = self.call(path, data)
            self.assertEqual((status, json.loads(body)["waiting"]), (403, True), path)
            self.assertNotIn(b"private", body)
        self.assertFalse((self.box / "in").exists())
        self.assertTrue(until(lambda: asked))
        QTest.qWait(50)
        self.assertEqual(asked, ["iPhone"])                 # Asked once, however often the phone tries.
        self.assertEqual((self.link.guest, self.link.here), ("", False))
        self.assertEqual(self.call(address="127.0.0.2")[0], 403)        # One question at a time.
        self.link.allow()
        self.assertEqual(self.call("state")[0], 200)

    def test_no(self):
        old = self.link.token
        self.assertEqual(self.call()[0], 200)
        self.link.deny()
        self.assertNotEqual(self.link.token, old)
        status, body, _ = self.call("state", key=old)
        self.assertEqual((status, json.loads(body)["trouble"]), (403, "Your PC did not allow this device."))
        self.assertEqual(self.link.guest, "")
        self.pair()                                         # The new code can be used.
        self.assertEqual(self.call("state")[0], 200)

    def test_no_answer_is_a_no(self):
        old = self.link.token
        self.assertEqual(self.call()[0], 200)
        with patch.object(phone, "ASK", -1):
            self.link.look()
        self.assertEqual((self.link.asking, self.link.token == old), (None, False))

    def test_how_long_it_is_kept(self):
        for keep in (phone.TODAY, phone.RESTART):
            self.link.start("127.0.0.1")
            self.pair(keep)
            self.link.last -= 3 * 3600                      # Three quiet hours.
            self.link.look()
            self.assertTrue(self.link.on, keep)
            self.assertEqual(json.loads(self.call("state")[1])["keep"], keep)
        with patch.object(phone, "DAY", -1):
            self.link.start("127.0.0.1")
            self.pair(phone.TODAY)
        self.link.look()
        self.assertFalse(self.link.on)
        self.link.start("127.0.0.1")
        self.assertEqual((self.link.guest, self.link.keep, self.link.asking), ("", phone.SHORT, None))

    def test_disconnect_from_the_phone(self):
        said = []
        self.link.left.connect(said.append)
        self.pair(phone.RESTART)
        self.port, key = urlsplit(self.link.url).port, self.link.token
        self.assertEqual(self.call("bye", b"")[0], 200)
        self.assertTrue(until(lambda: said and not self.link.on))
        self.assertEqual((said, self.link.guest), (["iPhone"], ""))
        self.assertNotEqual(self.link.token, key)

    def test_the_same_phone_at_a_new_address_asks_again(self):
        self.pair(phone.RESTART)
        self.assertEqual(self.call("state")[0], 200)
        self.assertTrue(until(lambda: self.link.here))
        self.assertEqual(self.call(address="127.0.0.2")[0], 403)        # Not while the first is there.
        self.assertEqual(self.link.asking, None)
        self.link.here = False
        self.assertEqual(self.call(address="127.0.0.2", headers={"User-Agent": "Other"})[0], 403)
        self.assertEqual(self.link.asking, None)
        self.assertEqual(self.call(address="127.0.0.2")[0], 200)
        self.assertEqual(self.call("state", address="127.0.0.2")[0], 403)
        self.link.allow(phone.RESTART)
        self.assertEqual(self.call("state", address="127.0.0.2")[0], 200)
        self.assertEqual(self.call("state")[0], 403)

    def test_a_copied_address_stays_out_of_histories(self):
        from ui.phone import secret
        data = secret(self.link.url)
        self.assertEqual(data.text(), self.link.url)
        for name in ("ExcludeClipboardContentFromMonitorProcessing", "CanIncludeInClipboardHistory"):
            self.assertTrue(data.hasFormat(f'application/x-qt-windows-mime;value="{name}"'))
        self.assertTrue(data.hasFormat("application/x-pacecrest-local"))

    def test_files_from_the_phone(self):
        self.pair()
        came, data = [], os.urandom(700_000)
        self.link.file_came.connect(came.append)
        for _ in range(2):
            self.assertEqual(self.call("upload?name=" + quote("Été 100% & 1.jpg", safe=""), data)[0], 200)
        self.assertEqual(self.call("upload?name=" + quote("../../evil.exe", safe=""), b"x")[0], 200)
        self.assertEqual(self.call("upload?name=empty.txt", b"")[0], 200)
        self.assertTrue(until(lambda: len(came) == 4))
        self.assertEqual(sorted(path.name for path in (self.box / "in").iterdir()),
                         ["empty.txt", "evil.exe", "Été 100% & 1 (2).jpg", "Été 100% & 1.jpg"])
        self.assertEqual((self.box / "in" / "Été 100% & 1.jpg").read_bytes(), data)
        with patch.object(phone, "SPARE", 1 << 60):
            code, reply, _ = self.call("upload?name=a.bin", b"x")
        self.assertEqual(code, 507)
        self.assertIn("free space", json.loads(reply)["trouble"])

    def test_a_broken_upload_leaves_nothing(self):
        self.pair()
        line = socket.create_connection(("127.0.0.1", urlsplit(self.link.url).port))
        line.sendall(f"POST /{self.link.token}/upload?name=a.jpg HTTP/1.1\r\nHost: x\r\nContent-Length: 5000\r\n\r\nhalf".encode())
        time.sleep(.3)
        line.close()
        self.assertTrue(until(lambda: (self.box / "in").exists() and not list((self.box / "in").iterdir())))

    def test_files_for_the_phone(self):
        self.pair()
        song = self.box / "Mój plik.mp3"
        song.write_bytes(bytes(range(256)) * 40)
        hidden = self.box / "private.txt"
        hidden.write_text("secret")
        self.assertEqual(self.link.offer([song, song, self.box]), 1)
        self.link.offer_text("https://example.com")
        state = json.loads(self.call("state")[1])
        self.assertEqual((state["files"][0]["name"], state["files"][0]["size"], state["text"]),
                         ("Mój plik.mp3", 10240, "https://example.com"))
        key = state["files"][0]["id"]
        code, data, headers = self.call(f"file/{key}/x.mp3")
        self.assertEqual((code, data), (200, song.read_bytes()))
        self.assertIn(quote("Mój plik.mp3"), headers["Content-Disposition"])
        code, data, headers = self.call(f"file/{key}/x.mp3", headers={"Range": "bytes=10-19"})
        self.assertEqual((code, data, headers["Content-Range"]), (206, song.read_bytes()[10:20], "bytes 10-19/10240"))
        for path in ("file/other/x", "file/../private.txt", "../private.txt", "file//x"):
            self.assertEqual(self.call(path)[0], 404, path)
        self.link.withdraw(song)
        self.assertEqual(self.call(f"file/{key}/x.mp3")[0], 404)

    def test_text_and_the_end(self):
        self.pair()
        said = []
        self.link.text_came.connect(said.append)
        self.assertEqual(self.call("text", "Olá\nhttps://example.com".encode())[0], 200)
        self.assertTrue(until(lambda: said))
        self.assertEqual(said, ["Olá\nhttps://example.com"])
        self.assertEqual(self.call("text", b"x" * (phone.TEXT * 4 + 1))[0], 413)
        self.port, token = urlsplit(self.link.url).port, self.link.token
        with patch.object(phone, "IDLE", -1):
            self.link.look()
        self.assertFalse(self.link.on)
        time.sleep(.5)
        with self.assertRaises(OSError):
            self.call(key=token)

    def test_the_right_network_comes_first(self):
        home, hotspot = ("192.168.2.14", "Wi-Fi", False, True), ("192.168.137.1", "Local Area Connection* 10", False, True)
        machine, cable = ("172.20.0.1", "vEthernet (WSL)", True, False), ("10.0.0.5", "Ethernet", False, False)
        self.assertEqual(phone.order([hotspot, machine, home], home[0])[0], home)
        self.assertEqual(phone.order([hotspot, home, cable], cable[0])[0], cable)
        self.assertEqual(phone.order([machine, home], machine[0])[0], home)     # A VPN or virtual network leads out.

    def test_says_where_it_stops(self):
        self.assertTrue(until(lambda: self.link.answers))
        self.assertFalse(self.link.knocked)         # The own test does not count as a phone.
        self.link.knock("192.168.2.20")
        self.assertTrue(self.link.knocked)
        port = urlsplit(self.link.url).port
        with patch.object(phone, "PORT", port):
            self.link.start("127.0.0.1")
        self.assertEqual(urlsplit(self.link.url).port, port)
        self.assertFalse(self.link.knocked)

    def test_follows_to_another_network(self):
        with patch.object(phone, "networks", lambda: [("127.0.0.1", "Hotspot")]):
            old, self.link.address = self.link.token, "192.168.2.251"
            self.link.look()
        self.assertEqual(self.link.address, "127.0.0.1")
        self.assertNotEqual(self.link.token, old)

    def test_one_copy(self):
        from services.single import Only, call_other
        place = f"Pacecrest-test-{os.getpid()}"
        self.assertFalse(call_other(place))
        only, called = Only(place=place), []
        only.called.connect(lambda: called.append(1))
        self.assertTrue(call_other(place))
        self.assertTrue(until(lambda: called))
        only.server.close()

    def test_firewall_rule(self):
        clear, add = firewall.commands(r"C:\A & B\Pacecrest.exe")
        self.assertIn(r'program="C:\A & B\Pacecrest.exe"', clear)
        self.assertIn("remoteip=localsubnet", add)
        self.assertIn("protocol=TCP", add)

    def test_names(self):
        for name, clean in (("a/b\\c.png", "c.png"), ("con.txt", "_con.txt"), ("  .. ", "File"), ("a\u202egnp.exe", "a_gnp.exe"),
                            ("x" * 300 + ".jpg", "x" * 120 + ".jpg"), ("what?.pdf ", "what_.pdf"), ("a:b", "a_b"),
                            (".hidden", "hidden")):
            self.assertEqual(safe_name(name), clean)
        self.assertEqual(device_of("Mozilla/5.0 (Linux; Android 17)"), "Android phone")

    def test_page_in_pacecrest(self):
        from pacecrest import Pacecrest
        from ui.physics import clock
        pacecrest = Pacecrest()
        self.addCleanup(pacecrest.shut_down)
        pacecrest.phone.where = lambda: self.box / "in"
        pacecrest.open_page("Phone")
        pacecrest.notch.expand()
        clock.settle()
        self.assertEqual(pacecrest.phone_page.stack.currentIndex(), 0)
        pacecrest.phone.start("127.0.0.1")
        self.assertEqual(pacecrest.phone_page.stack.currentIndex(), 1)
        self.assertGreater(len(pacecrest.phone_page.code.rows), 20)
        self.link.stop()
        self.link = pacecrest.phone
        pacecrest.notch.collapse()
        self.call()
        self.assertTrue(until(lambda: pacecrest.phone_page.stack.currentIndex() == 2))
        self.assertTrue(pacecrest.notch.is_open)            # The question comes to the person.
        self.assertEqual(pacecrest.tabs.name, "Phone")
        self.assertIn("connect with this iPhone?", pacecrest.phone_page.who.text())
        QTest.qWait(900)
        self.assertTrue(pacecrest.notch.is_open)            # And it stays, with the pointer elsewhere.
        pacecrest.phone_page.keeps["day"].click()
        pacecrest.phone_page.yes.click()
        self.assertEqual(pacecrest.phone_page.stack.currentIndex(), 1)
        self.assertEqual(pacecrest.phone_page.end.text(), "Disconnect")
        self.call("state")
        self.assertTrue(until(lambda: pacecrest.phone.here))
        self.assertIn("iPhone is connected", pacecrest.phone_page.state.text())
        self.call("upload?name=photo.jpg", b"x")
        self.assertTrue(until(lambda: pacecrest.phone_page.results.count() == 1))
        self.assertTrue(until(lambda: pacecrest.status.text() == "File received"))
        note = self.box / "note.txt"
        note.write_text("x")
        self.assertEqual(pacecrest.page_for([str(note)]), "Phone")
        pacecrest.phone_page.offer([str(note)])
        self.assertEqual(pacecrest.phone_page.offers.count(), 1)
        self.assertFalse(pacecrest.notch.grab().isNull())
        pacecrest.shut_down()
        self.assertFalse(pacecrest.phone.on)


if __name__ == "__main__":
    unittest.main()
