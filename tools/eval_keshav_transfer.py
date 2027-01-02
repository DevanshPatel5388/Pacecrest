"""Additional transfer check authored after implementation. No provider, filesystem or UI access."""
import random
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from services.keshav_route import route

# Five names per pattern. Do not count substitutions as independent sentences.
GROUPS = {
    "answer": [
        "Can you show me how to open {}?", "What does the {} dashboard track?",
        "Find out if {} has a new release", "Where should I store my {} invoices?",
        "Start a story about {}", "Compare this chart type with {}",
        "Translate 'open my {} file' into Hindi", "My {} app says stop listening. Why?",
        "Why would a nurse check {}?", "What if I remove the {} attachments?",
        "Explique le coût de {}", "Can you explain the {} formula in my attachment?",
        "Would it be safe to launch {}?", "Can you email {} to my supervisor?",
        "Write a script to find {} in a spreadsheet", "Stop me from forgetting {}",
        "How do I read this error code in {}?", "Can you find out what {} means?",
        "Summarize our discussion about {}", "Calculate how much {} declined from 80 to 60"],
    "files": [
        "Would you mind locating my {} workbook?", "Look for {} in Downloads",
        "Could you pull up the {} directory please?", "Open {}.docx", "Locate my {} slides",
        "Start up {}", "Launch {}", "Search this PC for {}", "Find my {} notes",
        "Where did I put my {} report?", "Get my latest {} presentation",
        "Show me my {} spreadsheet", "Open the {} folder for me", "Ouvre mon dossier {}",
        "Can you locate the {} file?"],
    "screen": [
        "Can you tell what this chart says about {}?", "What's on my screen behind {}?",
        "Can you read this popup for me, {}?", "Why is this graph falling near {}?",
        "Check the screen and explain {} in plain language", "What do you see on my screen in {}?",
        "Look at the visible {} window", "Analyze my display and identify {}",
        "Read the current {} dialog aloud", "Que vois-tu sur mon écran dans {} ?",
        "Describe that diagram for the {} report", "Is this warning safe to ignore in {}?",
        "Explain what I'm seeing in {}", "Interpret this dashboard for {}",
        "What does this error mean in {}?"]}
NAMES = ["Nova", "Alpha 22", "Fès", "Delta_12", "Kite-2026", "Orion", "São Paulo", "東京"]


def main():
    rng = random.Random(102)
    for wanted, patterns in GROUPS.items():
        hits = total = false_actions = 0
        for pattern in patterns:
            for name in rng.sample(NAMES, 5):
                request = pattern.format(name)
                got = route(request).kind
                total += 1
                hits += got == wanted
                false_actions += wanted == "answer" and got != wanted
        print(wanted, hits, "/", total, "ordinary questions diverted", false_actions)


if __name__ == "__main__":
    main()
