"""Turns speech into text, on this PC or with an AI the person connected.

The microphone runs only between a click and the next one. A recording is held in memory. For
the reader on this PC it is written to a file for a moment, and that file is deleted at once.
"""
import array
import hashlib
import io
import math
import os
import re
import sys
import threading
import wave
from pathlib import Path
from urllib.request import Request, urlopen

from PySide6.QtCore import QObject, QProcess, QTimer, Signal

RATE = 16000            # samples a second, what speech models listen to
MOST = 300              # seconds of one recording
PAUSE = 1.8             # seconds of silence that end a question
WAIT = 8                # seconds without any word that end a question
SOFT = 260              # loudness below which nothing counts as speech
ENGINE = Path(__file__).resolve().parent.parent / "voice" / ("whisper-cli.exe" if sys.platform == "win32" else "whisper-cli")
MODEL = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base-q5_1.bin"
MODEL_SHA = "a3733eda680ef76256db5fc5dd9de8629e62c5e7"
MODEL_SIZE = 57         # MB
TONGUES = {"Find the language by itself": "", "English": "en", "French": "fr", "Spanish": "es", "German": "de",
           "Italian": "it", "Portuguese": "pt", "Dutch": "nl", "Polish": "pl", "Russian": "ru", "Ukrainian": "uk",
           "Turkish": "tr", "Arabic": "ar", "Hebrew": "he", "Hindi": "hi", "Gujarati": "gu", "Punjabi": "pa",
           "Urdu": "ur", "Bengali": "bn", "Tamil": "ta", "Vietnamese": "vi", "Indonesian": "id", "Chinese": "zh",
           "Japanese": "ja", "Korean": "ko"}


def loudness(raw):
    """@param raw 16-bit samples. @return their root mean square, 0 to 32768."""
    samples = array.array("h", raw[:len(raw) // 2 * 2])[::4]     # A quarter of them tells enough.
    return math.sqrt(sum(value * value for value in samples) / len(samples)) if samples else 0.0


def as_wave(raw):
    """@return a WAV file with one channel of 16-bit samples."""
    out = io.BytesIO()
    with wave.open(out, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes(raw)
    return out.getvalue()


def tidy(text):
    """Take away what speech models write for sounds, such as [MUSIC] or (coughs)."""
    lines = [line.strip() for line in text.splitlines()]
    lines = [line for line in lines if line and not re.fullmatch(r"([\[(*].*[\])*]|\u266a.*)", line)]
    return re.sub(r"\s+", " ", " ".join(lines)).strip()


class Converted:
    """Brings the sound of a microphone that has a format of its own to 16-bit, 16000 a second, one channel."""

    def __init__(self, kind, channels, rate):
        """@param kind type code of the samples in the array module."""
        self.kind, self.channels, self.step = kind, channels, rate / RATE
        self.left = b""
        self.at = 0.0       # where the next sample is taken, in samples of the microphone

    def take(self, raw):
        size = array.array(self.kind).itemsize * self.channels
        raw = self.left + raw
        whole = len(raw) // size * size
        self.left = raw[whole:]
        samples = array.array(self.kind, raw[:whole])[::self.channels]
        scale = 32767 if self.kind == "f" else 1 / 65536 if self.kind == "i" else 1
        out, reach = array.array("h"), max(1, int(self.step))
        while self.at + reach <= len(samples):
            start = int(self.at)
            value = sum(samples[start:start + reach]) / reach * scale
            out.append(int(max(-32768, min(32767, value))))
            self.at += self.step
        self.at -= len(samples)
        if self.at < 0:         # Too few samples were left for one more. Keep them for the next time.
            keep = -int(math.floor(self.at))
            self.left = raw[whole - keep * size:whole] + self.left
            self.at += keep
        return out.tobytes()


class Microphone(QObject):
    """The default microphone of Windows."""
    came = Signal(bytes)
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.source = self.flow = self.change = None
        self.device_id = ""

    def start(self):
        """@return True when a microphone was found."""
        from PySide6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices
        device = QMediaDevices.defaultAudioInput()
        if self.device_id:
            device = next((d for d in QMediaDevices.audioInputs()
                           if bytes(d.id()).hex() == self.device_id), None)
            if device is None:
                self.failed.emit("Selected microphone disconnected. Choose another input.")
                return False
        if device.isNull():
            self.failed.emit("No microphone found. Connect one, or allow it in the Windows settings.")
            return False
        form = QAudioFormat()
        form.setSampleRate(RATE)
        form.setChannelCount(1)
        form.setSampleFormat(QAudioFormat.Int16)
        self.change = None
        if not device.isFormatSupported(form):
            form = device.preferredFormat()
            kind = {QAudioFormat.Int16: "h", QAudioFormat.Int32: "i", QAudioFormat.Float: "f"}.get(form.sampleFormat())
            if not kind:
                form.setSampleFormat(QAudioFormat.Int16)
            self.change = Converted(kind or "h", form.channelCount(), form.sampleRate())
        self.source = QAudioSource(device, form, self)
        self.flow = self.source.start()
        if self.flow is None:
            self.stop()
            self.failed.emit("The microphone could not be opened. Another app may be using it.")
            return False
        self.flow.readyRead.connect(self.read)
        source = self.source
        source.stateChanged.connect(lambda state: self.lost(source, state))
        return True

    def lost(self, source, state):
        if source is self.source and state.name == "StoppedState":
            self.failed.emit("Microphone stopped. Check the device and try again.")

    def read(self):
        if self.flow:
            raw = bytes(self.flow.readAll())
            self.came.emit(self.change.take(raw) if self.change else raw)

    def stop(self):
        """Let go of the microphone, so its sign in the taskbar goes away."""
        if self.source:
            self.read()
            source, self.source, self.flow = self.source, None, None
            source.stop()
            source.deleteLater()


class Voice(QObject):
    """Listens, and hands out what was said."""
    changed = Signal()              # listening, writing or ready are different
    level = Signal(float)           # loudness now, 0 to 1
    heard = Signal(str, str)        # who asked, the words
    said = Signal(str)              # something for the person to read
    unready = Signal()              # the person has to choose something first
    loaded = Signal(int, str)       # percent of the download, trouble or ""
    wrote = Signal(int, str, str)   # number of the recording, the words, trouble

    def __init__(self, folder, assistant, parent=None):
        """@param folder where the model is kept, or None. @param assistant the connected AIs."""
        super().__init__(parent)
        self.folder = folder / "voice" if folder else None
        self.assistant = assistant
        self.engine = ENGINE
        self.with_ai = False        # False writes on this PC
        self.tongue = ""            # language code, or empty to find it
        self.asked_by = ""          # who listens or waits for the words
        self.listening = self.writing = self.loading = False
        self.patient = False        # True does not end after a silence
        self.sound = bytearray()
        self.number = 0
        self.stop_loading = False
        self.quiet, self.spoke, self.floor = 0.0, False, 32768.0
        self.ear = Microphone(self)
        self.ear.came.connect(self.hear)
        self.ear.failed.connect(self.said)
        self.ear.failed.connect(self.input_error)
        self.process = QProcess(self)
        self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(self.broke)
        self.wrote.connect(self.take)
        self.loaded.connect(self.end_load)
        self.sweep()

    # What it needs

    @property
    def model(self):
        return self.folder / "ggml-base-q5_1.bin" if self.folder else None

    @property
    def has_model(self):
        return bool(self.model and self.model.is_file())

    @property
    def ready(self):
        return bool(self.assistant.ears()) if self.with_ai else self.has_model and self.engine.is_file()

    def set_with_ai(self, on):
        self.with_ai = on
        self.changed.emit()

    def load(self):
        """Download the model for this PC. Its progress comes with loaded."""
        if self.loading or not self.folder:
            return
        self.loading, self.stop_loading = True, False
        self.changed.emit()

        def run():
            part = self.folder / "download.part"
            try:
                self.folder.mkdir(parents=True, exist_ok=True)
                check, got, told = hashlib.sha1(), 0, -1
                with urlopen(Request(MODEL, headers={"User-Agent": "Pacecrest"}), timeout=30) as reply, part.open("wb") as file:
                    whole = int(reply.headers.get("Content-Length") or MODEL_SIZE * 1024 ** 2)
                    while block := reply.read(256 * 1024):
                        if self.stop_loading or got > 2 * MODEL_SIZE * 1024 ** 2:
                            raise InterruptedError
                        file.write(block)
                        check.update(block)
                        got += len(block)
                        if got * 100 // whole != told:
                            told = got * 100 // whole
                            self.tell(self.loaded, min(99, told), "")
                if check.hexdigest() != MODEL_SHA:
                    raise ValueError
                part.replace(self.model)
                self.tell(self.loaded, 100, "")
            except Exception as error:
                try:
                    part.unlink(missing_ok=True)
                except OSError:
                    pass
                self.tell(self.loaded, -1, "Download stopped" if isinstance(error, InterruptedError)
                          else "The download is damaged. Try again." if isinstance(error, ValueError)
                          else "The download failed. Check your internet connection and try again.")
        threading.Thread(target=run, daemon=True).start()

    def end_load(self, percent, _):
        if percent in (100, -1):
            self.loading = False
            self.changed.emit()

    def forget_model(self):
        if self.model:
            self.model.unlink(missing_ok=True)
        self.changed.emit()

    @staticmethod
    def tell(signal, *values):
        try:
            signal.emit(*values)
        except RuntimeError:
            pass                        # Pacecrest is closing.

    # Listening

    def input_error(self, _):
        if self.listening:
            self.cancel()

    def toggle(self, who, patient=False):
        """Start to listen, or stop and write down what was said.

        @param who comes back with heard. @param patient waits through every silence, for longer notes.
        """
        if who == "Ask" and getattr(self, "local_only", False) and self.with_ai:
            self.said.emit("Choose on-device transcription in Voice settings first.")
            return
        if self.listening:
            self.finish()
        elif self.writing:
            self.said.emit("Still writing down what you said")
        elif not self.ready:
            self.unready.emit()
        else:
            self.sound.clear()
            self.quiet, self.spoke, self.floor = 0.0, False, 32768.0
            self.asked_by, self.patient = who, patient
            if self.ear.start():
                self.listening = True
                self.changed.emit()
                self.said.emit("Listening\u2026 click the microphone when you are done" if patient
                               else "Listening\u2026 stops when you stop speaking")

    def hear(self, raw):
        """Take the next piece of sound."""
        if not self.listening or not raw:
            return
        self.sound += raw
        loud, length = loudness(raw), len(raw) / 2 / RATE
        self.floor = min(self.floor * (1 + .1 * length), max(loud, 1))    # The noise of the room.
        self.level.emit(min(1.0, loud / 5000))
        if loud > max(SOFT, min(3 * self.floor, 6 * SOFT)):
            self.quiet, self.spoke = 0.0, True
        else:
            self.quiet += length
        if len(self.sound) >= MOST * RATE * 2:
            self.said.emit(f"Stopped after {MOST // 60} minutes")
            self.finish()
        elif not self.patient and self.quiet >= (PAUSE if self.spoke else WAIT):
            self.finish()

    def finish(self):
        """Stop listening and write it down."""
        if not self.listening:
            return
        self.ear.stop()
        self.listening = False
        raw = bytes(self.sound)
        self.sound.clear()
        self.level.emit(0.0)
        if not self.spoke or len(raw) < RATE:         # Less than half a second.
            self.changed.emit()
            self.said.emit("I heard nothing. Check your microphone in the Windows settings."
                           if len(raw) > 2 * RATE else "Click the microphone, then speak")
            return
        self.write(raw)

    def cancel(self):
        """Stop, and forget what was said."""
        self.ear.stop()
        self.sound.clear()
        self.number += 1
        self.listening = self.writing = False
        if self.process.state() != QProcess.NotRunning:
            self.process.kill()
        self.changed.emit()

    # Writing

    def write(self, raw):
        if self.asked_by == "Ask" and getattr(self, "local_only", False) and self.with_ai:
            self.cancel()
            return
        self.number += 1
        self.writing = True
        self.changed.emit()
        if self.with_ai:
            number, tongue, links = self.number, self.tongue, self.assistant.ears()
            self.said.emit(f"{links[0].service.name} is writing it down\u2026" if links else "Writing it down\u2026")
            sound = as_wave(raw)

            def run():
                from services.assistant import Trouble
                try:
                    text, trouble = self.assistant.listen(sound, tongue, links), ""
                except Trouble as error:
                    text, trouble = "", str(error)
                except Exception:           # Replies come from outside.
                    text, trouble = "", "The reply could not be read. Try again."
                self.tell(self.wrote, number, text, trouble)
            threading.Thread(target=run, daemon=True).start()
            return
        self.said.emit("Writing it down\u2026")
        try:
            (self.folder / "said.wav").write_bytes(as_wave(raw))
        except OSError:
            self.take(self.number, "", "The recording could not be saved for a moment")
            return
        # Short names inside its own folder, because the reader may not know every letter in a user name.
        self.process.setWorkingDirectory(str(self.folder))
        self.process.start(str(self.engine), ["-m", self.model.name, "-f", "said.wav", "-l", self.tongue or "auto",
                                              "-nt", "-np", "-t", str(max(1, min(8, (os.cpu_count() or 2) - 1)))])

    def finished(self, code, status):
        out = bytes(self.process.readAllStandardOutput()).decode("utf-8", "replace")
        self.process.readAllStandardError()
        self.sweep()
        good = code == 0 and status == QProcess.NormalExit
        if self.writing:
            self.take(self.number, out if good else "",
                      "" if good else "This PC could not write it down. Choose your AI for it in Settings, Voice.")

    def broke(self, error):
        if error == QProcess.FailedToStart:
            self.sweep()
            self.take(self.number, "", "The speech reader could not start. A security app may be blocking it.")

    def sweep(self):
        """No recording stays on the disk."""
        try:
            if self.folder:
                (self.folder / "said.wav").unlink(missing_ok=True)
        except OSError:
            QTimer.singleShot(1000, self, self.sweep)

    def take(self, number, text, trouble):
        if number != self.number or not self.writing:
            return
        self.writing = False
        self.changed.emit()
        text = tidy(text)
        if text:
            self.said.emit("")
            self.heard.emit(self.asked_by, text)
        else:
            self.said.emit(trouble or "I could not make out any words. Try again, closer to the microphone.")

    def stop(self):
        """Pacecrest is closing."""
        self.stop_loading = True
        self.process.blockSignals(True)
        self.cancel()
        self.process.waitForFinished(1000)
        self.sweep()
