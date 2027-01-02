"""@file heldout.py
@brief Held-out cases for services/keshav_route.py and the retrieval of keshav_docs.py.

Written after the rules were frozen, with labels that say what a person would want, not what the
code does. The same author wrote code and cases, so this is not an independent test set.
Do not tune rules against this file; add new cases to dev cases instead and say so.

A routing case is (words, wanted route, options). Options: h = the chat has messages,
a = copied text is attached, r = four search results are on offer.
"""

ROUTING = [
    # Ordinary questions from many kinds of people. All belong to the AI.
    ("What's a fair markup for hand-made candles?", "answer", ""),
    ("find the area of a circle with radius 4", "answer", ""),
    ("Find me three synonyms for brave", "answer", ""),
    ("open a support ticket email for a broken printer", "answer", ""),
    ("Open ended questions I can ask in an interview?", "answer", ""),
    ("locate the femur on a skeleton, how would you describe it", "answer", ""),
    ("Find out how vaccines work", "answer", ""),
    ("find my mistake: 2+2=5", "answer", ""),
    ("find my next sentence for this essay about rivers", "answer", ""),
    ("Open my eyes to modern art, where do I start", "answer", ""),
    ("stop bits and parity, explain them", "answer", ""),
    ("cancel culture, summarise both sides", "answer", ""),
    ("quiet places to study in a big city?", "answer", ""),
    ("reset a Cisco switch to factory settings", "answer", ""),
    ("how do I clear the context menu clutter in Windows?", "answer", ""),
    ("remember to water the plants is a phrase, translate it to Spanish", "answer", ""),
    ("Do you remember what a subnet mask is?", "answer", ""),
    ("Can a dashboard chart mislead people?", "answer", ""),
    ("what makes a good error message?", "answer", ""),
    ("this graph theory homework is hard, explain Dijkstra", "answer", ""),
    ("I share my screen in meetings and feel nervous, any tips?", "answer", ""),
    ("design a login screen layout", "answer", ""),
    ("What does this page-fault interrupt do in an OS?", "answer", ""),
    ("is this warning label legally required on toys?", "answer", ""),
    ("write a python function that reads the screen resolution", "answer", ""),
    ("ouvre la fen\u00eatre, how do I say that politely?", "answer", ""),
    ("\u00bfC\u00f3mo encuentro el \u00e1rea de un tri\u00e1ngulo?", "answer", ""),
    ("summarize the first world war", "answer", ""),
    ("read me a bedtime story", "answer", ""),
    ("open the second one", "answer", ""),
    ("and what about the other option?", "answer", "h"),
    ("why is this graph going down?", "answer", "h"),
    ("make it shorter", "answer", "h"),
    ("no, I meant the budget one", "answer", "h"),
    ("look at my screen", "answer", "a"),
    ("open notepad", "answer", "a"),
    # Requests about what is on the screen, worded in ways the rules have not seen.
    ("Can you take a look at my screen?", "screen", ""),
    ("what's on my screen right now", "screen", ""),
    ("tell me what you see on my screen", "screen", ""),
    ("explain the chart on my screen", "screen", ""),
    ("help me with the error on my screen", "screen", "h"),
    ("have a look at this window", "screen", ""),
    ("what does this dialog want from me?", "screen", ""),
    ("why is this diagram showing two routers?", "screen", ""),
    ("is this popup safe to click?", "screen", ""),
    ("what is this error", "screen", ""),
    ("what am I seeing here", "screen", ""),
    ("check out what's on my monitor", "screen", ""),
    ("can you see what I'm looking at?", "screen", ""),
    ("read what's in front of me", "screen", ""),
    ("translate the text on my screen", "screen", ""),
    # Things on this PC.
    ("open calculator", "files", ""),
    ("please open paint", "files", ""),
    ("find my invoices folder", "files", ""),
    ("find the thesis draft folder", "files", ""),
    ("open budget.xlsx", "files", ""),
    ('locate "site survey"', "files", ""),
    ("find my tax documents", "files", ""),
    ("open the settings", "files", ""),
    ("launch notepad", "files", ""),
    ("can you open the calculator for me?", "files", ""),
    ("where did I put my lab report", "files", ""),
    ("search my PC for the network diagram", "files", ""),
    ("show me last week's presentation", "files", ""),
    # Control words and results.
    ("stop", "stop", ""),
    ("stop listening", "stop", ""),
    ("be quiet please", "stop", ""),
    ("ok stop now", "stop", ""),
    ("shut up", "stop", ""),
    ("forget the context", "reset", ""),
    ("remove the attachments", "reset", ""),
    ("remember that I use Celsius", "remember", ""),
    ("please remember I am learning French", "remember", ""),
    ("note for the future: I like tables", "remember", ""),
    ("open the third one", "pick", "r"),
    ("summarise the second one", "pick", "r"),
    ("read the last file", "pick", "r"),
    ("open number two", "pick", "r"),
    ("what's in the first one?", "pick", "r"),
]

# Retrieval: (document, question, text that must be among the parts sent). The room is small on purpose.
FILLER = ("General conditions apply to every section and are reviewed once a year by the team. ",
          "Records of each visit are filed with the office and kept for reference. ",
          "Further detail is given in the appendix that accompanies this document. ")


def document(*facts):
    """@return a long text with each fact buried between filler paragraphs."""
    rows = []
    for at, fact in enumerate(facts):
        for n in range(14):
            rows.append(f"Section {at + 1}.{n + 1}: " + FILLER[(at + n) % 3] * 2)
        rows.append(fact)
    rows += [FILLER[n % 3] * 2 for n in range(20)]
    return "\n".join(rows)


LEASE = document("The monthly parking fee is 85 dollars for each vehicle.",
                 "Tenants must give sixty days written notice before moving out.",
                 "Pets under 10 kilograms are allowed with a deposit.")
CLINIC = document("Autoclave validation happens every second Monday.",
                  "The emergency oxygen cylinder is stored beside room 14.")
NETWORK = document("The backup link uses VLAN 310 on port Gi0/4.",
                   "Firmware upgrades are done on the switch stack on Sunday at 2 a.m.")
BAKERY = document("Sourdough proofing takes 14 hours at 4 degrees.",
                  "The flour supplier delivers on Tuesdays and Fridays.")
RETRIEVAL = [
    (LEASE, "How much is parking each month?", "85 dollars"),
    (LEASE, "What notice do I have to give before moving out?", "sixty days"),
    (LEASE, "Can I keep a dog?", "Pets under 10"),                           # no shared word
    (LEASE, "what is the deposit rule for pets", "deposit"),
    (LEASE, "If I want to leave, how early do I need to tell them?", "sixty days"),     # paraphrase
    (CLINIC, "When is the autoclave validated?", "every second Monday"),
    (CLINIC, "Where is the oxygen cylinder?", "room 14"),
    (CLINIC, "how often do we check the sterilizer", "every second Monday"),       # synonym
    (NETWORK, "Which VLAN does the backup link use?", "VLAN 310"),
    (NETWORK, "When are firmware upgrades done?", "Sunday"),
    (NETWORK, "what port is the failover on", "Gi0/4"),                            # synonym
    (BAKERY, "How long does sourdough proof?", "14 hours"),
    (BAKERY, "Which days does the flour come?", "Tuesdays"),
    (BAKERY, "when do ingredients arrive", "Tuesdays"),                            # synonym
]
