"""Compare Phase 2 and Phase 3 local search on exactly the same typed intent.
Native Windows index timing requires an actual indexed Windows folder."""
import importlib.util
import json
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from services import commands, intents


def main(base):
    with tempfile.TemporaryDirectory(dir=Path.home() if sys.platform=="win32" else None) as raw:
        root=Path(raw).resolve()
        module=root/"old_commands.py"
        module.write_bytes(subprocess.check_output(["git","show",base+":services/commands.py"]))
        spec=importlib.util.spec_from_file_location("native_baseline",module)
        old=importlib.util.module_from_spec(spec)
        sys.modules[spec.name]=old
        spec.loader.exec_module(old)
        report={}
        for count in (250,2500,15000):
            folder=root/str(count)
            folder.mkdir()
            target=folder/"Unique quasar.pdf"
            target.touch()
            for i in range(count):
                group=folder/f"group{i//100}"
                group.mkdir(exist_ok=True)
                (group/f"ledger-{i:05}.pdf").touch()
            intent=intents.parse("find Unique quasar")
            for name,service in (("phase2",old),("phase3",commands)):
                times=[]
                for _ in range(3):
                    start=time.perf_counter()
                    found=service.search(intent,[folder])
                    times.append(round((time.perf_counter()-start)*1000,2))
                report[f"{count}-{name}"]={"first_ms":times[0],"repeat_median_ms":statistics.median(times[1:]),"complete":found.complete,"exact":bool(found.exact)}
        print(json.dumps(report,indent=2))


if __name__=="__main__":
    main(sys.argv[1])
