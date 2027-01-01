"""Problems found by the audit: saved data must survive damage and restores."""
import base64
import tempfile
import unittest
from pathlib import Path

from services import backup
from services.chats import Chats
from services.phone import RISKY
from services.places import Places


def plain(raw, decrypt=False):
    return raw


class Settings:
    def setValue(self, key, value):
        pass

    def sync(self):
        pass


class Audit(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.folder = Path(self.dir.name)

    def tearDown(self):
        self.dir.cleanup()

    def restore(self, text):
        files = {"notes.dat": base64.b64encode(text).decode()}
        backup.prepare(dict(files=files, settings={}), self.folder, plain)
        return backup.finish(self.folder, plain, Settings())

    def test_damaged_files_are_kept(self):
        for name, make in (("chats.dat", Chats), ("places.dat", Places)):
            (self.folder / name).write_bytes(b"damaged")
            self.assertTrue(make(self.folder / name, plain).lost)
            kept = list(self.folder.glob(Path(name).stem + ".unreadable-*"))
            self.assertEqual(kept[0].read_bytes(), b"damaged")

    def test_second_restore_keeps_the_first_data(self):
        (self.folder / "notes.dat").write_bytes(b"original")
        self.assertTrue(self.restore(b"one"))
        self.assertTrue(self.restore(b"two"))
        old = {path.read_bytes() for path in self.folder.glob("before-restore*/notes.dat")}
        self.assertEqual(old, {b"original", b"one"})

    def test_failed_restore_changes_nothing(self):
        (self.folder / "notes.dat").write_bytes(b"original")
        real, backup.write = backup.write, None

        def fail(path, raw):
            if path.name == "notes.dat":
                raise OSError("disk full")
            real(path, raw)
        backup.write = fail
        try:
            self.assertIs(self.restore(b"one"), False)
        finally:
            backup.write = real
        self.assertEqual((self.folder / "notes.dat").read_bytes(), b"original")

    def test_script_files_from_a_phone_are_marked(self):
        self.assertLessEqual({".msc", ".wsf", ".pif", ".chm", ".vbe", ".py", ".appinstaller"}, RISKY)


if __name__ == "__main__":
    unittest.main()
