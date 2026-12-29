import tempfile
import unittest
from pathlib import Path

from services import installed


class ProgramsTest(unittest.TestCase):
    def test_shortcuts_become_programs(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "Discord" / "app-1").mkdir(parents=True)
            (root / "Discord" / "app-1" / "Discord.exe").write_bytes(b"")
            targets = {"Word": "C:/Office/WINWORD.EXE", "Discord": str(root / "Discord" / "Update.exe"),
                       "Uninstall Word": "C:/Office/unins000.exe", "Notes": "C:/notes.txt"}
            for name in targets:
                (root / f"{name}.lnk").write_bytes(b"")
            found = installed.programs([root], lambda link: targets[Path(link).stem])
            self.assertEqual(found, [["discord.exe", "Discord"], ["winword.exe", "Word"]])


if __name__ == "__main__":
    unittest.main()
