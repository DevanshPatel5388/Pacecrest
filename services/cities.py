"""Finds a city by its name, also when it is spelled wrong. The list is part of Pacecrest, so nothing is sent.

It holds the places of the world with 15,000 people and more, from GeoNames (geonames.org, CC BY 4.0).
"""
import gzip
import heapq
import json
import math
import re
import threading
import unicodedata
from array import array
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

LIST = Path(__file__).resolve().parent.parent / "assets" / "cities.json.gz"
MARKS = re.compile("[\u0300-\u036f]")
SPECIAL = str.maketrans({"\u00df": "ss", "\u00f8": "o", "\u0142": "l", "\u0111": "d", "\u00e6": "ae", "\u0153": "oe",
                         "\u0131": "i", "\u00f0": "d", "\u00fe": "th"})
CLOSE = 90              # names with similar letters that are compared in full
ALIASES = 256           # most names of one city
FAR = 2.5               # how much less likely than the best a city may be


@dataclass(frozen=True)
class City:
    name: str
    where: str          # region and country
    lat: float
    lon: float
    zone: str
    people: int = 0

    def saved(self):
        """What Places remembers of it."""
        return dict(name=self.name[:40], lat=self.lat, lon=self.lon, zone=self.zone)


def fold(text):
    """Bring a name to plain small letters, so that Montr\u00e9al and montreal are the same."""
    text = MARKS.sub("", unicodedata.normalize("NFKD", text.casefold())).translate(SPECIAL)
    text = re.sub(r"['\u2019\u2018`.]", "", unicodedata.normalize("NFC", text))
    return re.sub(r"[\s,;/()\-\u2013]+", " ", text).strip()


def pairs(name):
    """The pairs of letters in a name, with its beginning marked."""
    name = f" {name}"
    return {name[i:i + 2] for i in range(len(name) - 1)}


def apart(typed, name, most):
    """How many letters are wrong, missing, extra or swapped. What follows the typed part of a name is free.

    @param most stop counting beyond this. @return the count, or most + 1.
    """
    name = name[:len(typed) + most]
    before, last = None, list(range(len(name) + 1))
    for i, a in enumerate(typed, 1):
        row = [i]
        for j, b in enumerate(name, 1):
            cost = min(last[j] + 1, row[j - 1] + 1, last[j - 1] + (a != b))
            if i > 1 and j > 1 and a == name[j - 2] and typed[i - 2] == b:
                cost = min(cost, before[j - 2] + 1)
            row.append(cost)
        if min(row) > most:
            return most + 1
        before, last = last, row
    return min(last)


class Cities:
    """The list, read once when it is first needed."""

    def __init__(self, path=LIST):
        self.path = path
        self.rows, self.names, self.near = [], [], {}
        self.lock = threading.Lock()

    def warm_up(self):
        """Read the list in the background, so the first letter finds it ready."""
        if not self.rows:
            threading.Thread(target=self.load, daemon=True).start()

    def forget(self):
        """Give the memory back. The list is read again when it is needed."""
        with self.lock:
            self.rows, self.names, self.near = [], [], {}

    def load(self):
        with self.lock:
            if self.rows:
                return
            data = json.loads(gzip.decompress(self.path.read_bytes()))
            lands, zones = data["countries"], data["zones"]
            rows, names, near = [], [], defaultdict(lambda: array("I"))
            for name, land, region, lat, lon, zone, people, others in data["cities"]:
                at = len(rows)
                rows.append(City(name, ", ".join(part for part in (region, lands.get(land, land)) if part),
                                 lat, lon, zones[zone], people))
                all_names = [fold(name), *(others.split("|") if others else ())][:ALIASES]
                names.append(all_names)
                for number, text in enumerate(all_names):
                    if number == 0 or text.isascii():
                        for pair in pairs(text):
                            near[pair].append(at * ALIASES + number)
            self.names, self.near = names, near
            self.rows = rows        # Last, because the others look at it.

    def search(self, text, most=4):
        """@return up to most cities, the likeliest first. "London, Canada" looks in one country or region only."""
        self.load()
        name, _, where = text.strip()[:80].partition(",")
        name, where = fold(name), fold(where)
        if len(name) < 2:
            return []
        scores = self.begins(name, where)
        if not scores and not where and " " in name:    # "london ontario" without a comma.
            first, _, last = name.rpartition(" ")
            scores = self.begins(first, last)
        if len(name) >= 4:
            for at, score in self.similar(name, where).items():
                scores[at] = max(score, scores.get(at, 0))
        best = sorted(scores, key=scores.get, reverse=True)[:most]
        return [self.rows[at] for at in best if scores[at] > scores[best[0]] - FAR]

    def fits(self, at, where):
        return not where or any(part.startswith(where) for part in map(fold, self.rows[at].where.split(", ")))

    def begins(self, name, where):
        """Cities that start with what was typed. @return {row: score}, where people count as well as letters."""
        scores = {}
        for at, names in enumerate(self.names):
            best = 0.0
            for number, text in enumerate(names):
                if text == name:
                    best = max(best, 1.2 if number else 1.5)
                elif text.startswith(name) and (number == 0 or not text.isascii()):
                    best = max(best, 1.0)
                elif number == 0 and f" {name}" in text:
                    best = max(best, .2)
            if best and self.fits(at, where):
                scores[at] = best + self.size(at)
        return scores

    def size(self, at):
        return math.log10(max(10, self.rows[at].people))

    def similar(self, name, where):
        """Cities that are spelled nearly like this. @return {row: score} as begins does."""
        wanted, shared = pairs(name), Counter()
        for pair in wanted:
            shared.update(self.near.get(pair, ()))
        most = 1 if len(name) < 5 else 2 if len(name) < 9 else 3

        def likely(key):
            at, number = divmod(key, ALIASES)
            return shared[key] / (len(wanted) + abs(len(self.names[at][number]) - len(name))) + self.rows[at].people / 1e9
        scores = {}
        for key in heapq.nlargest(CLOSE, shared, key=likely):
            at, number = divmod(key, ALIASES)
            wrong = apart(name, self.names[at][number], most)
            if wrong <= most and self.fits(at, where):
                scores[at] = max(scores.get(at, 0), self.size(at) + (.1 if number else .3) - wrong)
        return scores
