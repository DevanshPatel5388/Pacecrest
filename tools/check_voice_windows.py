"""Native smoke test with synthetic data; does not change indexing or launch applications."""
import json
import platform
import sys
import tempfile
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from services import commands, discovery, intents, native_search
from services.action_session import Request, Session

def main():
    if sys.platform != "win32":
        raise SystemExit("Windows required; no native evidence produced.")
    with tempfile.TemporaryDirectory(dir=Path.home()) as d:
        root=Path(d).resolve()
        (root/"Native contract fixture.txt").write_text("Pacecrest native fixture",encoding="utf-8")
        i=intents.Intent("find","Native contract fixture","file")
        session=Session(lambda:[root],approve=lambda *_:True)
        result=session.run(Request(session.session,"native","search",intent=i))
        # Run native probes before assertions, retaining evidence of catalog
        # availability even if a local search fails.
        rows=native_search.candidates([root],i)
        indexed=any(Path(x).name=="Native contract fixture.txt" for x in rows or ())
        app_rows=native_search.start_apps()
        registered=discovery.programs("notepad")
        print(json.dumps({"platform":platform.platform(),"index_query_returned":rows is not None,
            "fresh_fixture_indexed":indexed,"start_app_count":len(app_rows),
            "notepad_registration_count":len(registered),"search_state":result.state,
            "native_launch":"not attempted"},indent=2),flush=True)
        assert result.entities and result.entities[0].name=="Native contract fixture.txt",result.state
        r=session.run(Request(session.session,"native","read",query=result.query,reference=result.entities[0].reference))
        assert r.excerpt=="Pacecrest native fixture",r.state
        assert not commands.allowed(root/"not-here.txt",[root])
        print("local_search_and_read: pass",flush=True)
    return 0
if __name__=="__main__":
    raise SystemExit(main())
