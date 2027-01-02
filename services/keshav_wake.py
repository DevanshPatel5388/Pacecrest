"""One-shot local Windows speech grammar. No model downloads or dictation."""
import os
from pathlib import Path
from PySide6.QtCore import QObject, QProcess, Signal, QTimer

# No user-provided text is evaluated as PowerShell.
SCRIPT = r"""
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Speech
$r = [System.Speech.Recognition.SpeechRecognitionEngine]::new([cultureinfo]'en-US')
try {
  $g = New-Object System.Speech.Recognition.GrammarBuilder
  $g.Culture = [cultureinfo]'en-US'
  $g.Append('Hey Keshav')
  $r.LoadGrammar([System.Speech.Recognition.Grammar]::new($g))
  # Ordinary dictation competes for the words, so that similar ones are not taken for the name.
  # Its results are never read or kept: only the confidence of the name is printed.
  $r.LoadGrammar([System.Speech.Recognition.DictationGrammar]::new())
  $r.SetInputToDefaultAudioDevice()
  [Console]::WriteLine('ready')
  while ($true) {
    $hit=$r.Recognize([TimeSpan]::FromSeconds(4))
    if ($hit -and $hit.Text -eq 'Hey Keshav') {
      [Console]::WriteLine([int]($hit.Confidence*100))
    }
  }
} finally { $r.Dispose() }
"""


class Wake(QObject):
    heard = Signal()
    status = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.process = None

    def start(self, sensitivity):
        if self.process:
            return
        p = self.process = QProcess(self)
        self.threshold = sensitivity
        p.readyReadStandardOutput.connect(lambda: self.read(p))
        p.errorOccurred.connect(lambda *_: self.failed(p))
        p.finished.connect(lambda *_: self.failed(p))
        self.status.emit("Starting microphone")
        exe = Path(os.environ.get("SystemRoot", r"C:\Windows"))/"System32/WindowsPowerShell/v1.0/powershell.exe"
        p.start(str(exe), ["-NoProfile", "-NonInteractive", "-Command", SCRIPT])
        QTimer.singleShot(300000, self, lambda: self.stop() if p is self.process else None)

    def read(self, p):
        while self.process is p and p.canReadLine():
            line = bytes(p.readLine()).strip()
            if line == b"ready":
                self.status.emit("Mic on · Hey Keshav")
            elif line.isdigit() and self.threshold <= int(line) <= 100:
                self.stop()
                self.heard.emit()

    def failed(self, p):
        if self.process is p:
            self.stop()
            self.status.emit("Wake unavailable")

    def stop(self):
        p, self.process = self.process, None
        if p:
            p.kill()
            p.waitForFinished(400)
            p.deleteLater()
            self.status.emit("")
