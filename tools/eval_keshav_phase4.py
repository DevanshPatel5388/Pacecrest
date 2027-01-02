"""Unseen-at-implementation smoke set. No provider or desktop actions. Keep misses visible."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from services.keshav_route import route
from services.keshav_docs import Part, Document, choose

CASES = {
    "answer": [
        "Write a checklist for opening Excel files",
        "If I say read my screen, what information leaves my PC?",
        "Does this monitor support HDR?",
        "How do I turn off my display?",
        "What can I use instead of a spreadsheet?",
        "Translate 'look at my screen' into Spanish",
        "Explain how to interpret this diagram in my textbook",
        "Tell me about the film Open Season",
        "Do not open my tax return",
        "What does a sharp fall in revenue imply?",
        "Help me build a folder structure",
        "Why are my downloads slow?",
        "Define the word cancellation",
        "How would you design an error dialog?",
        "Write an email asking the client to review my screen",
        "Tell a story about a lost file",
        "Get me started with desktop publishing",
        "What does the word launch mean?",
        "Is my file likely to be corrupted?",
        "Should I clear context before sharing a laptop?"],
    "files": [
        "Track down my operating budget spreadsheet", "Retrieve the renewal reports",
        "Search for minutes in Documents", "Can you bring up the zoning directory?",
        "Locate my site photos", "Would you mind finding the boiler file?",
        "Where have I saved the lease?", "Show me the archived workbooks",
        "Find my résumé", "Look for tax receipts in Downloads",
        "Open site-plan.pdf", "I need my most recent quote from last month"],
    "screen": [
        "Read the active payment dialog", "Check this graph suddenly falling",
        "Why is that dashboard declining?", "What can you see on the monitor?",
        "Read the visible payroll window aloud", "Explain the popup I'm looking at",
        "Describe the current shipping chart", "What is the warning on my display?",
        "Interpret that diagram", "Can you check my display for mistakes?"],
    "stop": ["Quiet please", "Cancel now!", "Would you please stop talking?"],
    "reset": ["Forget this context", "Please drop all attachments"],
    "compare": ['Compare "north.txt" and "west.txt"', 'Compare "q1.csv" with "q2.csv"'],
}
# Each question competes with every other source. One passage fits.
DATA = [
    ("Field service invoices are due by Friday.", "What is the deadline for field service invoices?"),
    ("Battery replacement costs $1,240.", "What is the price of battery replacement?"),
    ("A waterproof enclosure is mandatory for marine use.", "What protection is needed offshore?"),
    ("Dispatch checks safety belts every Wednesday.", "How often are safety belts inspected?"),
    ("The north branch closed for renovations.", "Why did the north branch close?"),
    ("Depot deliveries happen twice weekly.", "When do parcels arrive at the depot?"),
    ("The parcel was damaged in transit.", "What happened to the parcel during transit?"),
    ("Renewals require proof of residency.", "What documentation is required for renewals?"),
    ("Français disponible sur demande.", "Comment obtenir le service en français?"),
    ("Annual leave requests go to human resources.", "Where should I send my vacation request?"),
    ("Consultant fees exclude travel.", "Do the consultant fees cover travel?"),
    ("The wireless network uses channel 36.", "Which channel is used for wireless?"),
    ("Approval expires in ninety days.", "Is approval valid for 90 days?"),
    ("Compressor 7 needs an oil change.", "Which compressor needs maintenance?"),
    ("The QA lead owns the acceptance checklist.", "Who owns the acceptance checklist?"),
    ("Rainwater is collected in a rooftop cistern.", "Where is rainwater stored?"),
    ("Meter readings rose from 22 to 31.", "How much did meter readings increase?"),
    ("Inventory counts are frozen during migration.", "Are inventory counts updated during migration?"),
    ("The west lift is reserved for freight.", "Can I use the west lift for freight?"),
    ("Invoice disputes must be filed in writing.", "How are disputes filed?"),
]


def main():
    for expected, rows in CASES.items():
        failures = [(q, route(q).kind) for q in rows if route(q).kind != expected]
        print(expected, len(rows)-len(failures), "/", len(rows), failures)
    parts = tuple(Part(str(i), body.ljust(80)) for i, (body, _) in enumerate(DATA))
    doc = Document("review", "line", parts)
    failed = [q for i, (_, q) in enumerate(DATA) if parts[i] not in choose(doc, q, 80)[0]]
    print("Passage retrieval", len(parts)-len(failed), "/", len(parts), failed)


if __name__ == "__main__":
    main()
