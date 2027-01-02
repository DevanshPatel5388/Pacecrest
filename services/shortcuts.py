"""The keys that work everywhere in Windows, and how a person's choice is read and written."""

ACTIONS = {     # name: (what it does, the keys it starts with). No keys means off.
    "search": ("Search or ask", "Ctrl+Alt+Space"),
    "note": ("Write a quick note", "Ctrl+Alt+N"),
    "speak": ("Speak a note", "Ctrl+Alt+M"),
    "hide": ("Hide or show the notch", "Ctrl+Alt+H"),
    "keshav": ("Talk to Keshav", ""),
    "keshav_stop": ("Stop Keshav and its microphone", ""),
    "paste": ("Paste the next queued item", ""),
}
MODS = {"Ctrl": 2, "Alt": 1, "Shift": 4}
KEYS = {"Space": 0x20, "PageUp": 0x21, "PageDown": 0x22, "End": 0x23, "Home": 0x24, "Left": 0x25, "Up": 0x26,
        "Right": 0x27, "Down": 0x28, "Insert": 0x2D,
        **{chr(code): code for code in (*range(0x30, 0x3A), *range(0x41, 0x5B))},
        **{f"F{n}": 0x6F + n for n in range(1, 25)}}
NAMES = {code: name for name, code in KEYS.items()}


def parse(text):
    """@return (Windows modifier bits, key code), or None when the keys cannot be a shortcut.

    One of Ctrl and Alt is needed, or a function key, so that plain typing never triggers anything.
    """
    *mods, key = text.split("+")
    if key not in KEYS or any(mod not in MODS for mod in mods):
        return None
    if not {"Ctrl", "Alt"} & set(mods) and not (key[0] == "F" and len(key) > 1):
        return None
    return sum(MODS[mod] for mod in set(mods)), KEYS[key]


def spell(mods, code):
    """@param mods names of the modifiers that are down. @return the text of a shortcut, or "" ."""
    text = "+".join([*(mod for mod in MODS if mod in mods), NAMES.get(code, "?")])
    return text if parse(text) else ""
