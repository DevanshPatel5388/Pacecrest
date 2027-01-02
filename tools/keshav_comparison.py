"""Export synthetic requests or score human-entered replies offline. Never connects to a service."""
import argparse
import json
import tempfile
from pathlib import Path

from eval_keshav_models import evaluate


class Replay:
    def __init__(self, rows):
        self.rows = rows
        self.requests = []

    def words_here(self, model, messages):
        self.requests.append({"messages": messages, "answer": ""})
        if self.rows is None:
            yield ""
            return
        row = self.rows[len(self.requests)-1]
        if row["messages"] != messages or not row["answer"].strip():
            raise ValueError(f"Missing reply or changed prompt at row {len(self.requests)}")
        yield row["answer"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["export", "manual", "integrated"])
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    export = args.operation == "export"
    rows = None if export else json.loads(args.file.read_text(encoding="utf-8"))
    bot = Replay(rows)
    report = []
    with tempfile.TemporaryDirectory() as folder:
        evaluate(bot, args.operation, Path(folder), report, day="Saturday, 02 January 2027")
    if export:
        with args.file.open("x", encoding="utf-8") as out:
            json.dump(bot.requests, out, indent=2, ensure_ascii=False)
    else:
        if len(rows) != len(bot.requests):
            raise ValueError("Expected one answer per test")
        print(args.operation, "offline replay. Check scoring manually. No live latency data.")
        print(report[1].split("| First words")[0])


if __name__ == "__main__":
    main()
