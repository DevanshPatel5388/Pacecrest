"""Cities for the Today page: the weather in some, the time in others.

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
PATIENCE = 20       # seconds before the same city is asked for again
MOST_WEATHER, MOST_CLOCKS = 12, 24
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


def forecast(cities, ask=get):
    """Ask for the weather of several cities at once.

    @return a report for each: {now, code, days: [(date, code, high, low)]}, in Celsius.
    """
    data = ask(FORECAST + urlencode({
        "latitude": ",".join(str(city["lat"]) for city in cities), "longitude": ",".join(str(city["lon"]) for city in cities),
        "current": "temperature_2m,weather_code", "daily": "weather_code,temperature_2m_max,temperature_2m_min",
        "forecast_days": 6, "timezone": ",".join(city["zone"] for city in cities), "temperature_unit": "celsius"}))
    rows = data if isinstance(data, list) else [data]
    if len(rows) != len(cities):
        raise ValueError("Not every city has an answer")
    return [dict(now=float(row["current"]["temperature_2m"]), code=int(row["current"]["weather_code"]),
                 days=[(datetime.fromisoformat(d).date(), int(c), float(high), float(low)) for d, c, high, low in zip(
                     row["daily"]["time"], row["daily"]["weather_code"], row["daily"]["temperature_2m_max"],
                     row["daily"]["temperature_2m_min"])]) for row in rows]


def key(city):
    return city["lat"], city["lon"]


class Places(QObject):
    """Remembers the cities, encrypted for this Windows user, and keeps the weather fresh."""
    changed = Signal()
    failed = Signal(str)
    found = Signal(str, object)     # what was looked for online, a list of City, or None without an answer
    reported = Signal(object, object)   # cities, their reports, or None without an answer

    def __init__(self, path=None, protect=None, parent=None):
        super().__init__(parent)
        self.path, self.protect = path, protect
        self.homes, self.clocks = [], []    # cities with their weather, and those with only their time
        self.at = 0                 # the city whose weather is shown
        self.reports = {}           # key(city): (when it came, report)
        self.asked = {}             # key(city): when it was asked for last
        self.warm = QLocale.system().measurementSystem() == QLocale.ImperialUSSystem    # Fahrenheit
        self.reported.connect(self.take)
        self.lost = False           # True when the saved cities could not be read
        if path and path.exists():
            try:
                data = json.loads(protect(path.read_bytes(), True))
                # One city had the weather until version 0.22.
                homes = data["homes"] if "homes" in data else [data["home"]] if data["home"] else []
                clocks = data["clocks"]
                for city in (*homes, *clocks):
                    ZoneInfo(city["zone"])
                    str(city["name"]), float(city["lat"]), float(city["lon"])
                self.homes, self.clocks = homes[:MOST_WEATHER], clocks[:MOST_CLOCKS]
                self.at = max(0, min(int(data.get("at", 0)), len(self.homes) - 1))
                self.warm = bool(data.get("warm", self.warm))
            except (OSError, ValueError, TypeError, KeyError):
                self.homes, self.clocks, self.at, self.lost = [], [], 0, True
                try:                # Keep the unreadable file instead of writing over it.
                    path.replace(path.with_suffix(f".unreadable-{int(time.time())}"))
                except OSError:
                    self.path = None

    @property
    def home(self):
        """The city whose weather is shown, or None."""
        return self.homes[self.at] if self.homes else None

    def report(self, city):
        """@return the weather of a city, or None while it is not known."""
        return self.reports.get(key(city), (0, None))[1]

    def degrees(self, celsius):
        return f"{round(celsius * 9 / 5 + 32 if self.warm else celsius)}\u00b0"

    def save(self):
        self.changed.emit()
        if not self.path:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            # An older Pacecrest reads "home".
            raw = self.protect(json.dumps(dict(home=self.home, homes=self.homes, at=self.at, warm=self.warm,
                                               clocks=self.clocks)).encode())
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
        """Add a city. @param use "weather" or "clock". @param city {name, lat, lon, zone}. @return True when it is new."""
        rows, most = (self.homes, MOST_WEATHER) if use == "weather" else (self.clocks, MOST_CLOCKS)
        same = next((i for i, row in enumerate(rows) if row["name"] == city["name"] and row["zone"] == city["zone"]
                     and abs(row["lat"] - city["lat"]) + abs(row["lon"] - city["lon"]) < .5), None)
        if same is not None:
            if use == "weather":
                self.show(same)
            self.failed.emit(f"{city['name']} is already here")
            return False
        if len(rows) >= most:
            self.failed.emit(f"{most} cities is the most here. Remove one first.")
            return False
        rows.append(city)
        if use == "weather":
            self.at = len(rows) - 1
        self.save()
        self.refresh()
        return True

    def show(self, at):
        """Turn to the weather of another city."""
        at = max(0, min(at, len(self.homes) - 1))
        if at != self.at:
            self.at = at
            self.save()

    def set_warm(self, on):
        """@param on True for Fahrenheit."""
        if on != self.warm:
            self.warm = on
            self.save()

    def remove(self, city):
        """Take a clock away."""
        self.clocks = [clock for clock in self.clocks if clock is not city]
        self.save()

    def stop_weather(self):
        """Take the shown city away. The one before it takes its place."""
        if self.homes:
            self.homes.pop(self.at)
            self.at = max(0, min(self.at, len(self.homes) - 1))
            self.save()

    def refresh(self):
        """Ask again where the last answer is old. Called when the page opens."""
        now = time.monotonic()
        old = [city for city in self.homes
               if (key(city) not in self.reports or now - self.reports[key(city)][0] >= FRESH)
               and now - self.asked.get(key(city), -PATIENCE) >= PATIENCE]
        if not old:
            return
        self.asked.update({key(city): now for city in old})

        def work():
            try:
                self.reported.emit(old, forecast(old))
            except RuntimeError:
                raise
            except Exception:       # Replies come from outside.
                self.reported.emit(old, None)
                raise
        self.background(work)

    def take(self, cities, reports):
        for city, report in zip(cities, reports or ()):
            self.reports[key(city)] = time.monotonic(), report
        self.changed.emit()
