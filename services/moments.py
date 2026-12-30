"""The time of day, written the way this person's Windows writes it."""
from datetime import time

from PySide6.QtCore import QLocale


def clock_text(moment):
    """@param moment a time or a datetime. @return such as 8:05 PM or 20:05."""
    at = time(moment.hour, moment.minute)
    # Some languages put a narrow space before PM, which not every font can draw.
    return QLocale.system().toString(at, QLocale.ShortFormat).replace("\u202f", " ")


def spell_time(value):
    """@param value "20:00", as it is saved. @return the same for reading."""
    return clock_text(time.fromisoformat(value))
