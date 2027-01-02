"""@file check_keshav.py
@brief What Keshav can do on the Windows PC this runs on. Run by the build server and by hand:

    .build\\Scripts\\python.exe tools\\check_keshav.py [report.md]

It needs no microphone, speaker or key. Speech for the wake test is made by Windows itself, so it
says nothing about a real voice in a real room. Every line of the report is a measurement of this
PC, and a check that cannot run says so.
"""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtWidgets import QApplication

import windows
from services import keshav_wake
from services.reader import Reader
from ui import keshav_screen as screen

OTHER = """
import sys
from PySide6.QtWidgets import QApplication, QWidget
from PySide6.QtCore import Qt
app = QApplication([])
window = QWidget()
window.setWindowTitle("Keshav capture target")
window.setStyleSheet("background:#c02060")
window.setAttribute(Qt.WA_StyledBackground)
window.setWindowFlag(Qt.WindowStaysOnTopHint)
window.setGeometry(100, 100, 500, 300)
window.show()
app.exec()
"""

lines = ["# Keshav on this Windows PC", ""]


def say(text):
    lines.append(text)
    print(text.encode("ascii", "replace").decode(), flush=True)


def powershell(script, env=None, timeout=120):
    exe = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    done = subprocess.run([str(exe), "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True,
                          text=True, timeout=timeout, env={**os.environ, **(env or {})})
    if done.returncode:
        raise RuntimeError(done.stderr.strip().split("\n")[0][:200])
    return done.stdout.split()


def voices():
    from PySide6.QtTextToSpeech import QTextToSpeech
    engines = QTextToSpeech.availableEngines()
    speaker = QTextToSpeech()
    names = [voice.name() for voice in speaker.availableVoices()]
    locales = [locale.name() for locale in speaker.availableLocales()]
    say(f"- Speech output: engines {engines}; voices {names}; languages {locales}")


def capture(app):
    child = subprocess.Popen([sys.executable, "-c", OTHER])
    try:
        target = None
        end = time.time() + 30
        while time.time() < end and not target:
            time.sleep(.5)
            app.processEvents()
            target = next((one for one in screen.windows_in_front()
                           if screen.title_of(one[0]) == "Keshav capture target"), None)
        if not target:
            say("- Window capture: FAILED, the test window was not listed")
            return
        time.sleep(1)
        taken = []
        for _ in range(5):
            start = time.perf_counter()
            image = screen.grab(target, app.primaryScreen())
            taken.append(time.perf_counter() - start)
        if image.isNull():
            say("- Window capture: FAILED, no picture")
            return
        color = image.pixelColor(image.width() // 2, image.height() // 2).name()
        say(f"- Window capture: {image.width()}x{image.height()} pixels, middle {color} (wanted #c02060), "
            f"median {sorted(taken)[2] * 1000:.0f} ms, listed as {target[1]}")
        front = screen.windows_in_front()
        say(f"- Windows listed on the screen: {len(front)}; test window is in front: {front[:1] == [target]}")
        start = time.perf_counter()
        screen.jpeg(image)
        say(f"- Picture encoding: {(time.perf_counter() - start) * 1000:.0f} ms")
    finally:
        child.kill()
        child.wait()


def reading(app):
    image = QImage(900, 200, QImage.Format_RGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    painter.setPen(QColor("black"))
    painter.setFont(QFont("Segoe UI", 28))
    painter.drawText(30, 80, "Error 0x80070005: Access is denied")
    painter.drawText(30, 150, "Quarterly revenue 4,250 dollars")
    painter.end()
    reader, got = Reader(), []
    reader.done.connect(got.append)
    reader.failed.connect(lambda why: got.append("FAILED " + why))
    start = time.perf_counter()
    reader.read(image)
    while not got and time.perf_counter() - start < 60:
        app.processEvents()
        time.sleep(.05)
    say(f"- Text reading of a rendered picture: {(time.perf_counter() - start):.1f} s, {' '.join(got)!r}")


SPEAK = """
Add-Type -AssemblyName System.Speech
$s = [System.Speech.Synthesis.SpeechSynthesizer]::new()
$i = 0
foreach ($v in $s.GetInstalledVoices()) {
  $s.SelectVoice($v.VoiceInfo.Name)
  foreach ($rate in -2, 0, 2) {
    $s.Rate = $rate
    $n = 0
    foreach ($words in $env:SAID.Split('|')) {
      $s.SetOutputToWaveFile((Join-Path $env:OUT ("{0}_{1}.wav" -f $n, $i)))
      $s.Speak($words)
      $s.SetOutputToNull()
      $n++
    }
    $i++
  }
}
Write-Output $i
"""

WAKE_WORDS = "Hey Keshav"
OTHER_WORDS = ["Hey Kevin", "Hey Keisha", "Hey cashew", "He shaved today", "Okay, what is next", "Hey, can you stop",
               "The weather is nice", "Pay Cash Have", "Hey there", "Take the exit",
               "Hey Kesha", "Hey Cassia", "Hey, catch up", "Hay cash is low", "Keep the change", "Hey, can you shop"]


NAME_ONLY = "$r.LoadGrammar([System.Speech.Recognition.Grammar]::new($g))"
DICTATION = "$r.LoadGrammar([System.Speech.Recognition.DictationGrammar]::new())"


def listen_to_files(grammar):
    """@return the wake script of the app, changed to read sound files with the given grammars."""
    script = keshav_wake.SCRIPT.replace(DICTATION, "").replace(NAME_ONLY, grammar)
    script = script.replace("$r.SetInputToDefaultAudioDevice()", "").replace("  [Console]::WriteLine('ready')\n", "")
    start = script.index("  while ($true) {")
    end = script.index("} finally")
    return (script[:start] + """  foreach ($file in Get-ChildItem $env:OUT -Filter *.wav | Sort-Object Name) {
    $r.SetInputToWaveFile($file.FullName)
    $hit = $r.Recognize()
    $score = 0
    if ($hit -and $hit.Text -eq 'Hey Keshav') { $score = [int]($hit.Confidence*100) }
    [Console]::WriteLine("$($file.BaseName):$score")
    $r.SetInputToNull()
  }
""" + script[end:])


def wake():
    """Run the grammar on sound files instead of the microphone, with and without dictation
    competing for the words, to choose between the two on numbers."""
    with tempfile.TemporaryDirectory() as folder:
        said = [WAKE_WORDS, *OTHER_WORDS]
        sets = powershell(SPEAK, dict(SAID="|".join(said), OUT=folder))
        for title, grammar in (("name only", NAME_ONLY),
                               ("name, with dictation competing (as the app does)", NAME_ONLY + "\n  " + DICTATION)):
            scores = {}
            for row in powershell(listen_to_files(grammar), dict(OUT=folder), timeout=600):
                name, _, score = row.partition(":")
                scores.setdefault(int(name.split("_")[0]), []).append(int(score))
            mine = scores.get(0, [])
            others = [score for number, found in scores.items() if number for score in found]
            say(f"- Wake grammar, {title}, on speech made by Windows ({sets[-1]} voice and speed sets, "
                "synthetic, no room noise):")
            for threshold in (50, 60, 70, 80, 90):
                heard = sum(score >= threshold for score in mine)
                false = sum(score >= threshold for score in others)
                say(f"    - confidence {threshold}: heard the name {heard}/{len(mine)}, "
                    f"woke on other words {false}/{len(others)}")
            woke = sorted({said[number] for number, found in scores.items() if number and max(found) >= 80})
            say(f"    - words that woke it at 80: {woke or 'none'}")


def apps():
    system = Path(os.environ["SystemRoot"]) / "System32"
    say("- Apps in System32: " + ", ".join(f"{name} {'yes' if (system / name).exists() else 'no'}"
                                          for name in ("calc.exe", "notepad.exe", "mspaint.exe")))


def main():
    if not windows.WINDOWS:
        raise SystemExit("This check needs Windows")
    app = QApplication([])
    for name, check in (("voices", voices), ("capture", lambda: capture(app)), ("reading", lambda: reading(app)),
                        ("wake", wake), ("apps", apps)):
        try:
            check()
        except Exception as error:          # A check that cannot run is reported, not hidden.
            say(f"- {name}: could not run: {type(error).__name__}: {str(error)[:200]}")
    say(f"- Locked: {windows.locked()}")
    if len(sys.argv) > 1:
        report = Path(sys.argv[1])
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    QCoreApplication.processEvents()


if __name__ == "__main__":
    main()
