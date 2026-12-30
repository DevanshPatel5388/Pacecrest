"""@file make_cities.py
@brief Make assets/cities.json.gz from the data of the package geonamescache.

Run by hand when the list should be renewed: python tools/make_cities.py <its data folder> assets/cities.json.gz
"""
import gzip, json, sys
from pathlib import Path
from zoneinfo import ZoneInfo
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from services.cities import fold
src, target = Path(sys.argv[1]), Path(sys.argv[2])
rows = json.loads((src / "cities15000.json").read_text("utf8")); rows = list(rows.values()) if isinstance(rows, dict) else rows
lands = json.loads((src / "countries.json").read_text("utf8")); lands = {c: v["name"] for c, v in lands.items()}
states = {c: v["name"] for c, v in json.loads((src / "us_states.json").read_text("utf8")).items()}
states["DC"] = "District of Columbia"
CA = {"01":"Alberta","02":"British Columbia","03":"Manitoba","04":"New Brunswick","05":"Newfoundland and Labrador","07":"Nova Scotia","08":"Ontario","09":"Prince Edward Island","10":"Quebec","11":"Saskatchewan","12":"Yukon","13":"Northwest Territories","14":"Nunavut"}
GB = {"ENG":"England","SCT":"Scotland","WLS":"Wales","NIR":"Northern Ireland"}
AU = {"01":"Australian Capital Territory","02":"New South Wales","03":"Northern Territory","04":"Queensland","05":"South Australia","06":"Tasmania","07":"Victoria","08":"Western Australia"}
def region(r):
    return {"US": states, "CA": CA, "GB": GB, "AU": AU}.get(r["countrycode"], {}).get(r["admin1code"], "")
zones, out, bad = {}, [], 0
for r in sorted(rows, key=lambda r: -r["population"]):
    try: ZoneInfo(r["timezone"])
    except Exception: bad += 1; continue
    name, alts = fold(r["name"]), []
    if r["population"] >= 100_000:
        seen = {name}
        for a in r["alternatenames"]:
            f = fold(a)
            latin = all(ord(c) < 128 for c in f)
            if f in seen or len(f) < (4 if latin else 2) or latin and not a[:1].isupper() or a.isupper() and latin: continue
            seen.add(f); alts.append(f)
    out.append([r["name"], r["countrycode"], region(r), round(r["latitude"], 3), round(r["longitude"], 3),
                zones.setdefault(r["timezone"], len(zones)), r["population"], "|".join(alts)])
data = json.dumps(dict(countries={c: lands[c] for c in sorted({r[1] for r in out}) if c in lands}, zones=list(zones), cities=out), ensure_ascii=False, separators=(",", ":")).encode()
target.write_bytes(gzip.compress(data, 9, mtime=0)); print(len(out), "cities", len(data), "->", target.stat().st_size, "bad", bad)
