"""@file check_local.py
@brief Download the smallest Qwen and ask it a question with the built engine.

Run by the build server: python tools/check_local.py <folder of llama-server.exe>
"""
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QCoreApplication

from services.assistant import Assistant
from services.local import Engine

NAME = "Qwen3.5 0.8B"


def main():
    """@brief Stop with an error when a real question gets no answer."""
    app = QCoreApplication([])
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        engine = Engine(Path(folder), Path(sys.argv[1]).resolve() / "llama-server.exe")
        said = []
        engine.progress.connect(lambda name, percent, trouble: said.append((percent, trouble)))
        engine.download(NAME)
        end = time.time() + 600
        while time.time() < end and not (said and said[-1][0] in (100, -1)):
            app.processEvents()
            time.sleep(.1)
        if not engine.has(NAME):
            raise SystemExit(f"No model: {said[-1:]}")
        bot = Assistant(engine=engine)
        for turn in ("loads the model", "model already loaded"):
            start, first, parts = time.time(), 0, []
            for text in bot.words_here(NAME, [dict(role="user", content="What is the capital of France? One word.")]):
                first = first or time.time() - start
                parts.append(text)
            print(f"{turn}: first words after {first:.1f} s, answer {''.join(parts)!r}")
            if not parts:
                raise SystemExit("No answer")
        engine.stop()


if __name__ == "__main__":
    main()
