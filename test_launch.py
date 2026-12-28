import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QBuffer, QIODevice, QSettings, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from services.former import bring_files, bring_settings
from services.launch import Launch, clean, find_icon, name_for, to_png
from ui.launch import SiteTile


def picture():
    image = QImage(32, 32, QImage.Format_RGB32)
    image.fill(QColor("red"))
    out = QBuffer()
    out.open(QIODevice.WriteOnly)
    image.save(out, "PNG")
    return bytes(out.data())


class LaunchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_addresses(self):
        for text, url in (("example.com/a?b=1", "https://example.com/a?b=1"), (" http://a.co ", "http://a.co"),
                          ("localhost:3000", "https://localhost:3000"), ("two words.com", ""), ("word", ""),
                          ("file:///C:/x.exe", ""), ("javascript:alert(1)", ""), ("ms-settings://a.b", ""),
                          ("https://me:pw@a.co", ""), ("a.co:x", ""), ("", "")):
            self.assertEqual(clean(text), url, text)
        self.assertEqual((name_for("https://www.youtube.com/x"), name_for("https://docs.google.com")), ("Youtube", "Docs"))

    def test_icon_comes_from_the_page_then_the_default_place(self):
        asked = []

        def get(url):
            asked.append(url)
            if url == "https://a.co":
                return "https://www.a.co/home/", b'<link rel="icon" sizes="16x16" href="s.png">' \
                    b'<link rel="shortcut icon" sizes="64x64" href="/big.svg">'
            return url, picture() if url.endswith("favicon.ico") else b"not a picture"
        self.assertTrue(find_icon("https://a.co", get))
        self.assertEqual(asked[1:], ["https://www.a.co/big.svg", "https://www.a.co/home/s.png",
                                     "https://www.a.co/favicon.ico"])
        self.assertEqual(to_png(b"junk"), "")

    def test_list_is_kept_and_limited(self):
        scramble = lambda raw, decrypt=False: raw[::-1]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sub" / "launch.dat"
            launch = Launch(path, scramble)
            launch.look_for_icon = lambda url: None
            for i in range(8):
                self.assertEqual(launch.add(f"site{i}.com"), "")
            self.assertIn("most", launch.add("one-more.com"))
            launch.remove("https://site0.com")
            self.assertIn("already", launch.add("site1.com"))
            launch.earlier("https://site2.com")
            launch.set_icon("https://site2.com", to_png(picture()))
            again = Launch(path, scramble)
            self.assertEqual([s.name for s in again.sites][:3], ["Site2", "Site1", "Site3"])
            self.assertTrue(again.sites[0].icon)

    def test_old_name_is_brought_over_once(self):
        with tempfile.TemporaryDirectory() as folder:
            local = Path(folder)
            for program, text, age in (("Vela", "new", 200), ("pythonw", "old", 100)):
                file = local / program / "Vela" / "todo.dat"
                file.parent.mkdir(parents=True)
                file.write_text(text)
                os.utime(file, (age, age))
            home = local / "Pacecrest"
            bring_files(local, home)
            self.assertEqual((home / "todo.dat").read_text(), "new")
            self.assertTrue((local / "Vela" / "Vela" / "todo.dat").exists())
            (home / "todo.dat").write_text("mine")
            bring_files(local, home)
            self.assertEqual((home / "todo.dat").read_text(), "mine")
            old, new = (QSettings(str(local / name), QSettings.IniFormat) for name in ("a.ini", "b.ini"))
            old.setValue("theme", "Ember")
            bring_settings(old, new)
            old.setValue("theme", "Aurora")
            bring_settings(old, new)
            self.assertEqual(new.value("theme"), "Ember")

    def test_home_row_opens_sites(self):
        from pacecrest import Pacecrest
        from ui.physics import clock
        if self.app.platformName() != "offscreen":
            self.skipTest("Needs offscreen Qt to leave the real clipboard alone")
        app = Pacecrest()
        app.launch.look_for_icon = lambda url: None
        app.notch.click()
        clock.settle()
        app.site_editor.open()
        QTest.keyClicks(app.site_editor.site, "nonsense")
        app.site_editor.put()
        self.assertFalse(app.launch.sites)
        app.site_editor.site.setText("example.com")
        QTest.keyClick(app.site_editor.site, Qt.Key_Return)
        app.site_editor.close()
        app.notch.expand()
        self.app.processEvents()
        clock.settle()
        opened = []
        app.browse = lambda url: opened.append(url.toString()) or True
        one = next(t for t in app.sites.findChildren(SiteTile) if t.caption == "Example" and t.isVisible())
        QTest.mouseClick(one, Qt.LeftButton)
        self.assertEqual(opened, ["https://example.com"])
        self.assertFalse(app.is_open)
        app.tasks.stop()
        app.notch.close()


if __name__ == "__main__":
    unittest.main()
