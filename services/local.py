"""Qwen on this PC, with the engine of llama.cpp that comes with Pacecrest.

A model is downloaded once, when the person asks for it. After that it answers without the
internet. The engine listens only on this PC, on a free port, and asks for a key that is
new every time. It is closed after a while without questions, to give the memory back.
"""
import ctypes
import hashlib
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener, urlopen

from PySide6.QtCore import QObject, QTimer, Signal

from services.wire import Trouble

ENGINE = Path(__file__).resolve().parent.parent / "llm" / ("llama-server.exe" if sys.platform == "win32"
                                                           else "llama-server")
CONTEXT = 8192          # tokens a conversation may have
START = 240             # seconds a model may take to load
IDLE = 180              # seconds without a question before the memory is given back
# Keep the engine small. One person asks one thing at a time, so one slot is enough. Without a
# limit it also keeps up to 8 GB of earlier chats in memory, and 32 restore points per slot.
LEAN = ["-np", "1", "--cache-ram", "0", "--ctx-checkpoints", "4"]
HUB = "https://huggingface.co/unsloth/{repo}-GGUF/resolve/main/{repo}-Q4_K_M.gguf"


@dataclass(frozen=True)
class Model:
    """One Qwen model that a person can download."""
    name: str
    size: int           # bytes of the download
    sha256: str
    ram: int            # GB of memory a PC should have
    use: str

    @property
    def file(self):
        return self.name.replace(" ", "-") + "-Q4_K_M.gguf"

    @property
    def address(self):
        return HUB.format(repo=self.name.replace(" ", "-"))

    @property
    def gigabytes(self):
        return f"{self.size / 1e9:.1f} GB"


MODELS = {model.name: model for model in (
    Model("Qwen3.5 0.8B", 532517120, "bd258782e35f7f458f8aced1adc053e6e92e89bc735ba3be89d38a06121dc517", 4,
          "Fastest. Short questions and quick rewrites. Often wrong on harder things."),
    Model("Qwen3.5 2B", 1280835840, "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223", 6,
          "Light. Rewriting, summaries and simple questions."),
    Model("Qwen3.5 4B", 2740937888, "00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4", 8,
          "Balanced. Writing, translation and everyday work."),
    Model("Qwen3.5 9B", 5680522464, "03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8", 16,
          "Best answers, but slower. Longer writing and help with code."),
)}


def memory():
    """@return the memory of this PC in GB, rounded as it is sold, or 0 when unknown."""
    try:
        if sys.platform == "win32":
            class Status(ctypes.Structure):
                _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32), ("total", ctypes.c_uint64),
                            ("rest", ctypes.c_uint64 * 6)]
            status = Status(length=ctypes.sizeof(Status))
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return 0
            total = status.total
        else:
            total = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
        return round(total / 1024 ** 3)
    except (OSError, ValueError, AttributeError):
        return 0


def suggest(ram):
    """@return the name of the model that suits a PC with this much memory."""
    return ("Qwen3.5 9B" if ram >= 16 else "Qwen3.5 4B" if ram >= 8 else
            "Qwen3.5 2B" if ram >= 6 or not ram else "Qwen3.5 0.8B")


def online():
    """@return False when Windows knows of no connection."""
    if sys.platform != "win32":
        return True
    try:
        return bool(ctypes.windll.wininet.InternetGetConnectedState(ctypes.byref(ctypes.c_uint32()), 0))
    except (OSError, AttributeError):
        return True


def tie(process):
    """Let Windows close the engine when Pacecrest ends, even by a crash. @return the job to keep."""
    if sys.platform != "win32":
        return None
    try:
        from ctypes import wintypes

        class Basic(ctypes.Structure):
            _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("flags", wintypes.DWORD),
                        ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("e", wintypes.DWORD),
                        ("f", ctypes.c_size_t), ("g", wintypes.DWORD), ("h", wintypes.DWORD)]

        class Extended(ctypes.Structure):
            _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6), ("limits", ctypes.c_size_t * 4)]

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateJobObjectW.restype = wintypes.HANDLE
        kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        job = kernel.CreateJobObjectW(None, None)
        limits = Extended()
        limits.basic.flags = 0x2000             # Kill on close of the job.
        kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits))
        kernel.AssignProcessToJobObject(job, int(process._handle))
        return job
    except (OSError, AttributeError):
        return None


class Engine(QObject):
    """Downloads models and runs one of them."""
    progress = Signal(str, int, str)        # model, percent (-1 when it stopped), trouble

    def __init__(self, folder, engine=ENGINE, parent=None):
        """@param folder where models are kept, or None. @param engine the llama-server program."""
        super().__init__(parent)
        self.folder, self.engine = folder, Path(engine)
        self.loading = ""           # model that is being downloaded
        self.cancelled = threading.Event()
        self.lock = threading.Lock()
        self.process = self.job = None
        self.name, self.base, self.key = "", "", ""
        self.busy, self.last = 0, 0.0
        self.sleep = QTimer(self)
        self.sleep.setInterval(30_000)
        self.sleep.timeout.connect(self.rest)
        self.sleep.start()

    @property
    def there(self):
        """@return whether this Pacecrest has the engine."""
        return bool(self.folder) and self.engine.is_file()

    def path(self, name):
        return self.folder / MODELS[name].file

    def has(self, name):
        return bool(self.folder) and name in MODELS and self.path(name).is_file()

    def downloaded(self):
        return [name for name in MODELS if self.has(name)]

    def download(self, name):
        """Get a model. Its progress comes with progress. A stopped download goes on later."""
        if self.loading or not self.folder:
            return
        model, self.loading = MODELS[name], name
        self.cancelled.clear()

        def run():
            part = self.folder / (model.file + ".part")
            try:
                self.folder.mkdir(parents=True, exist_ok=True)
                got = part.stat().st_size if part.is_file() else 0
                if got > model.size:
                    got = 0
                if shutil.disk_usage(self.folder).free < model.size - got + 500_000_000:
                    raise Trouble(f"Not enough free disk space. {model.gigabytes} are needed.")
                check = hashlib.sha256()
                if got:
                    with part.open("rb") as file:
                        while block := file.read(1024 ** 2):
                            check.update(block)
                if got < model.size:
                    headers = {"User-Agent": "Pacecrest"}
                    if got:
                        headers["Range"] = f"bytes={got}-"
                    with urlopen(Request(model.address, headers=headers), timeout=60) as reply:
                        if got and reply.status != 206:         # The server starts over.
                            got, check = 0, hashlib.sha256()
                        told = -1
                        with part.open("ab" if got else "wb") as file:
                            while block := reply.read(256 * 1024):
                                if self.cancelled.is_set():
                                    raise InterruptedError
                                file.write(block)
                                check.update(block)
                                got += len(block)
                                if got > model.size:
                                    raise ValueError
                                if got * 100 // model.size != told:
                                    told = got * 100 // model.size
                                    self.tell(name, min(99, told), "")
                if got < model.size:
                    raise ConnectionError
                if check.hexdigest() != model.sha256:
                    raise ValueError
                part.replace(self.path(name))
                percent, trouble = 100, ""
            except InterruptedError:
                percent, trouble = -1, "Download paused. Press Download to go on."
            except Trouble as error:
                percent, trouble = -1, str(error)
            except ValueError:
                part.unlink(missing_ok=True)
                percent, trouble = -1, "The download is damaged. Try again."
            except Exception:
                percent, trouble = -1, "The download broke off. Check your internet, then press Download to go on."
            self.loading = ""
            self.tell(name, percent, trouble)
        threading.Thread(target=run, daemon=True).start()

    def cancel(self):
        self.cancelled.set()

    def delete(self, name):
        if name == self.name:
            self.stop()
        try:
            self.path(name).unlink(missing_ok=True)
        except OSError:
            return False
        return True

    def tell(self, *values):
        try:
            self.progress.emit(*values)
        except RuntimeError:
            pass                        # Pacecrest is closing.

    def running(self, name):
        return self.name == name and bool(self.base) and self.process is not None and self.process.poll() is None

    def command(self, name, port):
        return [str(self.engine), "-m", str(self.path(name)), "--host", "127.0.0.1", "--port", str(port),
                "-c", str(CONTEXT), "--jinja", *LEAN]

    def ensure(self, name):
        """Start a model, or keep the one that runs. Call it in the background. @return (address, key)."""
        with self.lock:
            self.last = time.time()
            if self.running(name):
                return self.base, self.key
            if not self.there:
                raise Trouble("This copy of Pacecrest has no engine for models. Install the newest version.", "other")
            if not self.has(name):
                raise Trouble(f"{name} is not downloaded on this PC", "model")
            self.stop()
            with socket.socket() as probe:
                probe.bind(("127.0.0.1", 0))
                port = probe.getsockname()[1]
            key = secrets.token_urlsafe(24)
            try:
                self.process = subprocess.Popen(
                    self.command(name, port), env={**os.environ, "LLAMA_API_KEY": key}, stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except OSError:
                raise Trouble("Qwen could not start. A security app may be blocking it.", "other") from None
            process, self.job = self.process, tie(self.process)
            self.name = name
            opener = build_opener(ProxyHandler({}))
            end = time.time() + START
            while time.time() < end and process.poll() is None:
                try:
                    with opener.open(f"http://127.0.0.1:{port}/health", timeout=2) as reply:
                        if reply.status == 200 and json.loads(reply.read(1000)).get("status") == "ok":
                            self.base, self.key, self.last = f"http://127.0.0.1:{port}/v1", key, time.time()
                            return self.base, self.key
                except (HTTPError, OSError, ValueError):
                    pass                # Still loading.
                time.sleep(.2)
            self.stop()
            raise Trouble(f"{name} could not start. This PC may not have enough free memory: close other apps or "
                          "choose a smaller model.", "other")

    def rest(self):
        if self.process and self.base and not self.busy and time.time() - self.last > IDLE:
            self.stop()

    def stop(self):
        """Close the engine and give its memory back."""
        process, self.process = self.process, None
        self.base = self.name = self.key = ""
        if process and process.poll() is None:
            process.kill()
            try:
                process.wait(5)
            except subprocess.TimeoutExpired:
                pass
