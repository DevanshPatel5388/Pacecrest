"""@file check_local.py
@brief Download the smallest Qwen and ask it a question with the built engine.

Run by the build server: python tools/check_local.py <folder of llama-server.exe>
"""
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QCoreApplication

from services.assistant import Assistant
from services.local import LEAN, Engine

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
        compare(app, Path(folder), engine.engine)


class Roomy(Engine):
    """@brief The engine with its own defaults, to compare with."""

    def command(self, name, port):
        return [part for part in super().command(name, port) if part not in LEAN]


def held(process):
    """@return the private memory of a process in MB."""
    ask = f"(Get-Process -Id {process.pid}).PrivateMemorySize64"
    return int(subprocess.check_output(["powershell", "-NoProfile", "-Command", ask], text=True)) // 1024 ** 2


def compare(app, folder, program):
    """@brief Print what the engine holds after several chats, with and without its limits."""
    for label, kind in (("engine defaults", Roomy), ("kept small", Engine)):
        engine = kind(folder, program)
        bot = Assistant(engine=engine)
        seen = []
        for chat in range(8):
            text = " ".join(f"note{chat}x{n}" for n in range(500)) + " Reply with the word ok."
            said = [dict(role="user", content=text)]
            said.append(dict(role="assistant", content="".join(bot.words_here(NAME, said))[:200]))
            said.append(dict(role="user", content="Again, one word."))
            start = time.time()
            next(iter(bot.words_here(NAME, said)), None)
            seen.append((held(engine.process), round(time.time() - start, 1)))
        print(f"{label}: MB and seconds for a follow-up after each chat: {seen}")
        engine.stop()


if __name__ == "__main__":
    main()
