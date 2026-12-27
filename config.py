import json, os
DATA = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "Lumi")
os.makedirs(DATA, exist_ok=True)
PATH = os.path.join(DATA, "settings.json")
S = {"accent": "#ff6fb5", "accent2": "#f6d29a", "background": "#3a102e", "opacity": 218,
     "speak": True, "voice": "en-US-AriaNeural", "mic": "", "wake_word": True, "duck": 0.12, "light": False, "player": "spotify"}
if os.path.exists(PATH):
    S.update(json.load(open(PATH)))


def mix(a, b, f):
    return "#" + "".join(f"{round(int(a[i:i+2], 16) * (1 - f) + int(b[i:i+2], 16) * f):02x}" for i in (1, 3, 5))


def palette():
    """(tlo, drugie tlo, tekst, tekst pomocniczy)"""
    if S["light"]:
        return mix(S["accent"], "#ffffff", 0.87), mix(S["accent"], "#ffffff", 0.74), "#2b1426", "#6d4a63"
    return S["background"], mix(S["background"], "#000000", 0.55), "#fff2f8", "#e9c3da"


def save():
    json.dump(S, open(PATH, "w"))
