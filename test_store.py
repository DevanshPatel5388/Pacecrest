"""The Microsoft Store package."""
import sys
import unittest
import xml.dom.minidom
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools"))

from make_msix import package_version
from services import store


class StoreTest(unittest.TestCase):
    def test_version_the_store_accepts(self):
        self.assertEqual((package_version("0.25.0"), package_version("1.0.2")), ("1.25.0.0", "2.0.2.0"))

    def test_manifest(self):
        text = (ROOT / "msix" / "AppxManifest.xml").read_text(encoding="utf-8")
        xml.dom.minidom.parseString(text)
        self.assertIn(f'TaskId="{store.TASK}"', text)
        self.assertIn('Name="DevanshPatel.Pacecrest"', text)


if __name__ == "__main__":
    unittest.main()
