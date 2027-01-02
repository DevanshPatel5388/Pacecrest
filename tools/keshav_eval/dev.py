"""@file dev.py
@brief Development cases: used while the rules were written, so their score shows no generalization.

See heldout.py for the format.
"""

ROUTING = [(text, "answer", "") for text in (
    "Find the derivative of x squared", "Open a savings account, how does that work?",
    "find me a good recipe for dinner", "Find my mistake in this code", "open the pod bay doors",
    "Find out why the sky is blue", "Open source licences, explain them", "find my way to learn French",
    "How do I split my screen in Windows 11?", "Is this chart type good for time series data?",
    "Stop the spread of a forest fire, how?", "cancel my subscription politely, draft it",
    "Remember when the internet was slow?", "What is the best screen size for coding?",
    "Explain this page layout technique", "What does this error mean: ECONNREFUSED", "Fix this:\nfor i in x",
    "open the second one", "What is DNS?", "write a cover letter for a nurse", "how do I find a file in Linux?",
    "Why is the sky dark at night?", "Give me a workout plan", "Translate 'open the door' to German",
)] + [("why is this graph declining?", "answer", "h"), ("open calculator", "answer", "a")] \
  + [(text, "screen", "") for text in (
      "look at my screen", "what am I looking at?", "why is this graph declining?", "what does this error mean?",
      "explain this chart", "read my screen", "can you see my screen?", "what's on my screen")] \
  + [(text, "files", "") for text in (
      "open calculator", "find my thesis folder", "Open my Networking folder", 'find "budget 2026"',
      "open report.pdf", "find my r\u00e9sum\u00e9", "open notepad", "open windows settings")] \
  + [(text, "stop", "") for text in ("stop", "Please cancel.", "be quiet", "stop talking")] \
  + [(text, "reset", "") for text in ("clear the context", "forget the context", "reset attachments")] \
  + [(text, "remember", "") for text in ("Remember that I prefer French answers", "remember I study at night")] \
  + [(text, "pick", "r") for text in ("open the second one", "summarize the first file", "open the last one",
                                      "read 3", "open the fourth result")]
