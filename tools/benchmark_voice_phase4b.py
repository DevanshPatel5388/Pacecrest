"""Synthetic scan and parser stress; reports parent CPU/RSS only."""
import argparse
import math
import statistics
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[1])
p.add_argument("--samples", type=int, default=10)
p.add_argument("--sizes", nargs="+", type=int, default=[1000, 15000, 50000, 100000])
a = p.parse_args()
sys.path.insert(0, str(a.source.resolve()))
from services import commands, intents, document_search
from test_native_intelligence import pdf_bytes

def stats(items):
    return "/".join(f"{v:.2f}" for v in (items[0], statistics.median(items), sorted(items)[math.ceil(len(items)*.95)-1], max(items)))

def main():
    for count in a.sizes:
        with tempfile.TemporaryDirectory(dir=Path.home() if sys.platform=="win32" else None) as d:
            root=Path(d).resolve()
            (root/"Unique quasar.pdf").touch()
            for i in range(count):
                folder=root/str(i//100)
                folder.mkdir(exist_ok=True)
                (folder/f"ledger-{i:06}.pdf").touch()
            i=intents.parse("find Unique quasar")
            elapsed=[]; cpu=[]; first=[]; exact=partial=0
            for _ in range(a.samples):
                start=time.perf_counter()
                c=time.process_time()
                preview=[]
                def report(found):
                    if found.matches and not preview:
                        preview.append((time.perf_counter()-start)*1000)
                r=commands.search(i,[root],progress=report)
                elapsed.append((time.perf_counter()-start)*1000)
                cpu.append((time.process_time()-c)*1000)
                if preview: first.extend(preview)
                exact+=bool(r.exact);partial+=not r.complete
            trigger=time.monotonic()+.005
            r=commands.search(i,[root],cancelled=lambda:time.monotonic()>=trigger)
            print(count,"n",a.samples,"elapsed first/median/p95/max ms",stats(elapsed),"CPU",stats(cpu),"preview",stats(first) if first else "not delivered","exact",exact,"partial",partial,
                  "cancel excess ms",round(max(0,time.monotonic()-trigger)*1000,2),"cancel rows",len(r.matches),flush=True)
    data=pdf_bytes()
    for parallel in (1,4,8):
        def match(_):
            start=time.monotonic()
            r=document_search.matches(data,".pdf","glacier needle",timeout=6)
            return (r== (True,False), (time.monotonic()-start)*1000)
        with ThreadPoolExecutor(parallel) as pool:
            results=list(pool.map(match,range(24)))
        print("PDF",parallel,sum(x[0] for x in results),len(results),"ms",stats([x[1] for x in results]),flush=True)
    if sys.platform=="linux":
        import resource
        print("parent peak KiB",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__ == "__main__":
    main()
