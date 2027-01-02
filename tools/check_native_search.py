"""Opt-in Windows acceptance check, no indexing/configuration changes.

Run from source with an existing, already indexed local folder and its known
ordinary document filename. Prints states/counts only, not paths or contents.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from services import commands, discovery, intents, native_search


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", help="Explicitly authorized local indexed folder")
    parser.add_argument("filename", help="Known supported file name inside the folder")
    opts = parser.parse_args()
    if sys.platform != "win32":
        parser.error("Native Windows required")
    root=commands.root_for(opts.folder)
    if root is None or not commands.safe_words(opts.filename):
        parser.error("Choose a local permitted folder and ordinary filename")
    intent=intents.Intent("find",opts.filename,"file")
    raw=native_search.candidates([root], intent)
    result=commands.search(intent,[root],limit=0)
    valid=any(m.path.name.casefold()==opts.filename.casefold() and m.source=="index" for m in result.matches)
    packaged=len([p for name,ident in native_search.start_apps() if (p:=discovery.packaged(name,ident))])
    print(json.dumps({"index_available": raw is not None, "known_target_returned": valid,
                      "result_is_partial": not result.complete, "supported_packaged_apps": packaged},indent=2))
    return 0 if valid and not result.complete else 1


if __name__=="__main__":
    raise SystemExit(main())
