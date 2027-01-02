"""Synthetic local benchmark. No user directories or network services."""
import math
import statistics
import sys
import tempfile
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from services import commands, intents
from test_native_intelligence import pdf_bytes


def trial(_):
    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw).resolve()
        (root / "report.pdf").write_bytes(pdf_bytes())
        start = time.monotonic()
        found = commands.search(intents.parse("find PDF about glacier needle"), [root])
        return len(found.matches), found.complete, round(time.monotonic()-start, 3)


def measure(root, count):
    for i in range(count):
        folder = root / str(i//100)
        folder.mkdir(exist_ok=True)
        (folder / f"ledger-{i:05}.pdf").touch()
    (root / "Unique quasar.pdf").touch()
    query = intents.parse("find Unique quasar")
    samples, cpu, hits, partial = [], [], 0, 0
    for _ in range(20):
        start, before = time.perf_counter(), time.process_time()
        found = commands.search(query, [root])
        samples.append((time.perf_counter()-start)*1000)
        cpu.append((time.process_time()-before)*1000)
        hits += bool(found.exact)
        partial += not found.complete
    trigger = time.monotonic()+.005
    commands.search(query, [root], cancelled=lambda: time.monotonic() >= trigger)
    latency = time.monotonic()-trigger
    print(count, "first median p95 max CPU-median cancel-ms",
          *(round(v, 3) for v in (samples[0], statistics.median(samples),
            sorted(samples)[math.ceil(.95*len(samples))-1], max(samples), statistics.median(cpu))),
          round(latency*1000, 3) if latency >= 0 else "finished", "exact", hits, "partial", partial, flush=True)


if __name__ == "__main__":
    for n in (1, 4, 8):
        with ThreadPoolExecutor(n) as pool:
            print(n, list(pool.map(trial, range(8))), flush=True)
    for count in (250, 2500, 15000):
        with tempfile.TemporaryDirectory() as raw:
            measure(Path(raw).resolve(), count)
    if sys.platform == "linux":
        import resource
        print("parent peak KiB", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
