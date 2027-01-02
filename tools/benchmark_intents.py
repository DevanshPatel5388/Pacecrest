"""Reproducible, synthetic search benchmark; run on a settled machine.

Usage: python tools/benchmark_intents.py BASE_SHA
BASE_SHA is a local Git object containing Phase 1 services/commands.py.
No user files or network access.
"""
import gc
import importlib.util
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from services import commands, intent_actions, intents


def timed(fn):
    start = time.perf_counter()
    result = fn()
    return round((time.perf_counter() - start) * 1000, 2), result


def main(base):
    with tempfile.TemporaryDirectory(dir=Path.home() if sys.platform == "win32" else None) as raw:
        root = Path(raw).resolve()
        before = root / "baseline.py"
        before.write_bytes(subprocess.check_output(["git", "show", base + ":services/commands.py"]))
        spec = importlib.util.spec_from_file_location("intent_baseline", before)
        old = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = old
        spec.loader.exec_module(old)
        report = {}
        for n in (250, 2500, 15000):
            folder = root / f"tree-{n}"
            folder.mkdir()
            for i in range(n):
                group = folder / f"group-{i//100}"
                group.mkdir(exist_ok=True)
                (group / f"ledger-{i:05}.pdf").touch()
            target = folder / "Unique quasar.pdf"
            target.touch()
            for key, fn in (
                ("phase1", lambda: old.search(old.parse("find Unique quasar"), [folder])),
                ("phase2", lambda: commands.search(intents.parse("find Unique quasar"), [folder])),
            ):
                cold, result = timed(fn)
                repeat = [timed(fn)[0] for _ in range(2)]
                report[f"{n}-{key}"] = {"first_ms": cold, "repeat_median_ms": statistics.median(repeat),
                                       "complete": result.complete, "exact": bool(result.exact)}
        query = "could you find the largest video files please"
        elapsed, _ = timed(lambda: [intents.parse(query) for _ in range(1000)])
        report["intent_mean_ms"] = round(elapsed / 1000, 4)
        folder = root / "tree-250"
        match = commands.search(intents.parse("find Unique quasar"), [folder]).exact
        elapsed, _ = timed(lambda: [intent_actions.execute(match, ("open",), lambda: [folder], {"open": lambda _: True}) for _ in range(100)])
        report["mock_dispatch_mean_ms"] = round(elapsed / 100, 4)
        tracemalloc.start()
        for _ in range(3):
            commands.search(intents.parse("find ledger"), [folder])
        gc.collect()
        first, _ = tracemalloc.get_traced_memory()
        for _ in range(10):
            commands.search(intents.parse("find ledger"), [folder])
        gc.collect()
        last, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        report["python_heap_retained_delta_bytes"] = last-first
        report["python_heap_peak_bytes"] = peak
        start = time.process_time()
        time.sleep(.25)
        report["idle_core_cpu_ms_250ms"] = round((time.process_time()-start)*1000, 3)
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main(sys.argv[1])
