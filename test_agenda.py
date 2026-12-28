import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from services.agenda import fetch, on_day, parse

ICS = b"""BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Test//EN
BEGIN:VEVENT
UID:1
SUMMARY:Class
DTSTART;TZID=Eastern Standard Time:20261207T090000
DTEND;TZID=Eastern Standard Time:20261207T100000
RRULE:FREQ=WEEKLY;BYDAY=MO
END:VEVENT
BEGIN:VEVENT
UID:2
SUMMARY:Holiday
DTSTART;VALUE=DATE:20261228
DTEND;VALUE=DATE:20261229
END:VEVENT
BEGIN:VEVENT
UID:3
SUMMARY:Dropped
STATUS:CANCELLED
DTSTART:20261228T150000Z
DTEND:20261228T160000Z
END:VEVENT
END:VCALENDAR
"""


class AgendaTest(unittest.TestCase):
    def test_repeating_and_all_day_events(self):
        day = date(2026, 12, 28)
        events = parse(ICS.replace(b"\n", b"\r\n"), day)
        self.assertEqual([e.title for e in on_day(events, day)], ["Holiday", "Class"])
        self.assertEqual(on_day(events, day)[0].when(), "All day")
        self.assertEqual(on_day(events, day + timedelta(days=1)), [])

    def test_sources(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.ics"
            path.write_bytes(ICS)
            self.assertEqual(fetch(str(path)), ICS)
        with self.assertRaises(ValueError):
            fetch("http://example.org/a.ics")


if __name__ == "__main__":
    unittest.main()
