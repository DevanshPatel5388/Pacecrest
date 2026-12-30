"""Cities for the Today page: the weather of one, the time in a few others.

Cities are found in a list that is part of Pacecrest. Only when the person asks to look
online, the name goes to Open-Meteo's place finder. The forecast comes from Open-Meteo,
which gets the coordinates of the city for the weather. Clocks need no internet.
"""
import json
import threading
import time
from datetime import datetime
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from PySide6.QtCore import QIODevice, QLocale, QObject, QSaveFile, Signal

from services.cities import City

FIND = "https://geocoding-api.open-meteo.com/v1/search?"
FORECAST = "https://api.open-meteo.com/v1/forecast?"
FRESH = 30 * 60     # seconds before the weather is asked for again
MOST = 4            # clocks
SKIES = ((0, "sun", "Clear"), (2, "partly", "Partly cloudy"), (3, "cloud", "Cloudy"), (48, "fog", "Fog"),
         (57, "rain", "Drizzle"), (67, "rain", "Rain"), (77, "snow", "Snow"), (82, "rain", "Showers"),
         (86, "snow", "Snow showers"), (99, "storm", "Thunderstorm"))


def sky(code):
    """@return (icon, words) for a WMO weather code."""
    return next(((icon, words) for most, icon, words in SKIES if code <= most), ("cloud", "Cloudy"))


def get(url):
    with urlopen(Request(url, headers={"User-Agent": "Pacecrest"}), timeout=12) as reply:
        return json.loads(reply.read(1024**2))


def find(text, ask=get):
    """Ask Open-Meteo for places that are not in the list of Pacecrest. @return up to five cities."""
    found = []
    for row in ask(FIND + urlencode({"name": text, "count": 5})).get("results") or []:
        try:
            ZoneInfo(row["timezone"])   # Leave out a place whose time cannot be shown.
            where = ", ".join(str(row[part])[:40] for part in ("admin1", "country") if row.get(part))
            found.append(City(str(row["name"])[:40], where, float(row["latitude"]), float(row["longitude"]),
                              row["timezone"], int(row.get("population") or 0)))
        except (KeyError, ValueError, TypeError, OSError):
            continue
    return found


def forecast(city, warm, ask=get):
    """@param warm True for Fahrenheit. @return {now, code, days: [(date, code, high, low)]}."""
    data = ask(FORECAST + urlencode({
        "latitude": city["lat"], "longitude": city["lon"], "current": "temperature_2m,weather_code",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min", "forecast_days": 6, "timezone": city["zone"],
        "temperature_unit": "fahrenheit" if warm else "celsius"}))
    day = data["daily"]
    return dict(now=round(data["current"]["temperature_2m"]), code=int(data["current"]["weather_code"]),
                days=[(datetime.fromisoformat(d).date(), int(c), round(h), round(low)) for d, c, h, low in zip(
                    day["time"], day["weather_code"], day["temperature_2m_max"], day["temperature_2m_min"])])


class Places(QObject):
    """Remembers the cities, encrypted for this Windows user, and keeps the weather fresh."""
    changed = Signal()
    failed = Signal(str)
    found = Signal(str, object)     # what was looked for online, a list of City, or None without an answer
    reported = Signal(object, object)

    def __init__(self, path=None, protect=None, parent=None):
        super().__init__(parent)
        self.path, self.protect = path, protect
        self.home, self.clocks, self.report = None, [], None
        self.asked = None
        self.warm = QLocale.system().measurementSystem() == QLocale.ImperialUSSystem
        self.reported.connect(self.take)
        if path and path.exists():
            try:
                data = json.loads(protect(path.read_bytes(), True))
                self.home, self.clocks = data["home"], data["clocks"][:MOST]
                for city in [*self.clocks, *([self.home] if self.home else [])]:
                    ZoneInfo(city["zone"])
            except (OSError, ValueError, TypeError, KeyError):
                self.home, self.clocks = None, []

    def save(self):
        self.changed.emit()
        if not self.path:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            raw = self.protect(json.dumps(dict(home=self.home, clocks=self.clocks)).encode())
            out = QSaveFile(str(self.path))
            if not out.open(QIODevice.WriteOnly) or out.write(raw) != len(raw) or not out.commit():
                raise OSError("disk error")
        except OSError as error:
            self.failed.emit(f"Cities not saved: {error}")

    def background(self, work):
        def run():
            try:
                work()
            except RuntimeError:
                pass                # Pacecrest is closing.
            except Exception:       # Replies come from outside.
                try:
                    self.failed.emit("The weather service did not answer. Check your internet connection.")
                except RuntimeError:
                    pass
        threading.Thread(target=run, daemon=True).start()

    def look_online(self, text):
        """The answer comes with found."""
        def work():
            try:
                rows = find(text)
            except Exception:       # Replies come from outside.
                rows = None
            self.found.emit(text, rows)
        self.background(work)

    def keep(self, use, city):
        """@param use "weather" or "clock". @param city {name, lat, lon, zone}."""
        if use == "weather":
            self.home, self.report, self.asked = city, None, None
            self.save()
            self.refresh()
        elif any(clock["name"] == city["name"] and clock["zone"] == city["zone"] for clock in self.clocks):
            self.failed.emit(f"{city['name']} is already here")
        elif len(self.clocks) >= MOST:
            self.failed.emit(f"{MOST} clocks is the most. Remove one first.")
        else:
            self.clocks.append(city)
            self.save()

    def remove(self, city):
        self.clocks = [clock for clock in self.clocks if clock is not city]
        self.save()

    def stop_weather(self):
        self.home = self.report = self.asked = None
        self.save()

    def refresh(self):
        """Ask again when the last answer is old. Called when the notch opens."""
        now = time.monotonic()
        if not self.home or (self.asked is not None and now - self.asked < FRESH):
            return
        self.asked, city = now, self.home

        def work():
            try:
                self.reported.emit(city, forecast(city, self.warm))
            except Exception:
                self.asked = None
                raise
        self.background(work)

    def take(self, city, report):
        if city is self.home:
            self.report = report
            self.changed.emit()
