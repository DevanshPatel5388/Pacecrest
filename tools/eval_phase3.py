"""Frozen template stress set. Report accuracy by template as well as by example."""
import sys
from pathlib import Path
from collections import Counter

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from services.keshav_route import route

CASES = {
    "answer": ["How do I open a bank account for {}?", "Find the square root of {}", "What is {}?",
               "Explain how to open a file in {}", "How can I stop {} from freezing?",
               "Translate the word {} into French", "Write a report on {}", "Find out why {} failed"],
    "files": ["Find my {} file", "Open the {} folder", "Could you locate my {} file?",
              "Search my computer for {}", "Bring up the {} directory", "Where did I save my {}?",
              "Please open {}.pdf", "Show me my {} spreadsheet", "Can you find my {} folder?"],
    "screen": ["Read my screen for {}", "Explain this error about {}", "What is on my screen near {}?",
               "Check my display for {}", "Describe this chart to me about {}", "Look at my screen, {}",
               "Can you analyze this diagram for {}?", "Translate what is on my screen into {}"],
}
NAMES = "Everest 529 Atlas résumé Zürich 研究 Ottawa Reno Delta-7 Invoices".split()


def evaluate():
    for label, templates in CASES.items():
        hits = Counter()
        for pattern in templates:
            for name in NAMES:
                hits[pattern] += int(route(pattern.format(name)).kind == label)
        print(label, sum(hits.values()), "/", len(templates)*len(NAMES), "perfect templates",
              sum(v == len(NAMES) for v in hits.values()), "/", len(templates))


if __name__ == "__main__":
    evaluate()
