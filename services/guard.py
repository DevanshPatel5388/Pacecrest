"""The privacy rules of the clipboard: what is held back, what leaves the clipboard and what may come back.

Nothing in this module writes to disk or talks to the network.
"""
from pathlib import Path
from time import monotonic

from PySide6.QtCore import QObject, QTimer, Signal

import windows
from services.sensitive import ORDINARY, POTENTIAL, SENSITIVE, classify

HELD = (SENSITIVE, POTENTIAL)
NOTICE = "Sensitive content detected. Excluded from clipboard history."
EXPIRY = {"Remove it after 30 seconds": 30, "Remove it after 60 seconds": 60, "Remove it after 2 minutes": 120,
          "Leave it until I clear it": 0}
UNDO = {"10 seconds": 10, "30 seconds": 30, "Off (strict)": 0}


class Recovery:
    """What Clear history took away, held in memory for a short time."""

    def __init__(self, clock=monotonic):
        self.clock = clock
        self.discard()

    def keep(self, what, seconds):
        """Replace whatever was held. @param what anything true. @param seconds zero keeps nothing."""
        self.discard()
        if what and seconds > 0:
            self.what, self.deadline = what, self.clock() + seconds

    @property
    def waiting(self):
        if self.what is not None and self.clock() >= self.deadline:
            self.discard()
        return self.what is not None

    def take(self):
        """@return what was held, once, or None when it is gone or too old."""
        what = self.what if self.waiting else None
        self.discard()
        return what

    def discard(self):
        self.what, self.deadline = None, 0.0


class Guard(QObject):
    """Settings and timers of clipboard privacy."""
    emptied = Signal()          # a secret was removed from the clipboard
    gone = Signal()             # what Clear history held can no longer come back

    def __init__(self, clipboard, parent=None):
        super().__init__(parent)
        self.clipboard = clipboard
        self.on = True                  # secrets are kept out of the history
        self.expire_after = 60          # seconds on the clipboard, 0 leaves them
        self.undo_for = 10              # seconds, 0 turns recovery off
        self.changes = 0                # counts clipboard changes where Windows cannot
        self.secret_stamp = None        # the clipboard state that holds the last secret
        self.recovery = Recovery()
        self.expiry = QTimer(self)
        self.expiry.setSingleShot(True)
        self.expiry.timeout.connect(self.expire)
        self.fade = QTimer(self)
        self.fade.setSingleShot(True)
        self.fade.timeout.connect(self.forget)
        clipboard.dataChanged.connect(self.changed)

    def changed(self):
        self.changes += 1

    def stamp(self):
        """@return a number that is different after every change of the clipboard."""
        return windows.clipboard_sequence() if self.native() else self.changes

    @staticmethod
    def native():
        from PySide6.QtWidgets import QApplication
        return windows.WINDOWS and QApplication.platformName() == "windows"

    # What may be kept

    def level(self, text, markup=""):
        return classify(text, markup) if self.on else ORDINARY

    @staticmethod
    def secret(value):
        """Tell if a value must not leave this PC or be listed, whatever the history setting says."""
        return isinstance(value, str) and classify(value) in HELD

    @staticmethod
    def level_of(clip):
        """@return the level of a clip's text. Checked once: a long text takes a while, and a clip never changes."""
        if not hasattr(clip, "privacy"):
            clip.privacy = classify(clip.value) if isinstance(clip.value, str) else ORDINARY
        return clip.privacy

    def holds_secret(self, clip):
        return self.level_of(clip) in HELD

    def eligible(self, clip):
        """Only text that was checked and found ordinary, and references to files, may come back."""
        return isinstance(clip.value, Path) or isinstance(clip.value, str) and self.level_of(clip) == ORDINARY

    # The active clipboard

    def watch(self):
        """The clipboard holds a secret now. Start the time until it is removed."""
        self.secret_stamp = self.stamp()
        self.expiry.stop()
        if self.expire_after:
            self.expiry.start(self.expire_after * 1000)

    def expire(self, tries=5):
        """Remove the secret, unless something newer was copied."""
        self.expiry.stop()
        stamp = self.secret_stamp
        if stamp is None or stamp != self.stamp():
            self.secret_stamp = None
            return False
        if self.empty(stamp):
            self.secret_stamp = None
            self.emptied.emit()
            return True
        if tries:       # Another program holds the clipboard for a moment.
            QTimer.singleShot(200, self, lambda: self.expire(tries - 1))
        return False

    def empty(self, stamp):
        if self.native():
            return windows.empty_clipboard(stamp)
        self.clipboard.clear()
        return True

    def clear_active(self):
        """For Clear history: remove a secret that is still on the clipboard."""
        data = self.clipboard.mimeData()
        if data is not None and data.hasText() and self.secret(data.text()):
            self.secret_stamp = self.stamp()
        return self.expire()

    # Recovery

    def hold(self, what):
        """Keep what Clear history removed, if the rules allow it. @return the seconds it is kept."""
        seconds = self.undo_for if self.on else 0     # Without the checks nothing may come back.
        self.recovery.keep(what, seconds)
        self.fade.stop()
        if not self.recovery.waiting:
            return 0
        self.fade.start(seconds * 1000)
        return seconds

    def forget(self):
        """Drop what was held: its time is over, or the person left."""
        self.fade.stop()
        self.recovery.discard()
        self.gone.emit()
