"""Sprawdza na GitHubie, czy jest nowsza Lumi."""
import json
import os
import tempfile
import threading
import urllib.request

REPO = "TWOJ_LOGIN/lumi"  # <- wpisz swoj login z GitHuba
VERSION = "1.6"


def number(text):
    return tuple(int(x) for x in text.lstrip("vV").split("."))


def check(ask, show):
    def work():
        try:
            url = f"https://api.github.com/repos/{REPO}/releases/latest"
            with urllib.request.urlopen(url, timeout=8) as r:
                release = json.load(r)
            tag = release["tag_name"]
            if number(tag) <= number(VERSION):
                return
            link = next(a["browser_download_url"] for a in release["assets"] if a["name"] == "LumiSetup.exe")

            def update():
                show("done", "Downloading update…")
                try:
                    path = os.path.join(tempfile.gettempdir(), "LumiSetup.exe")
                    urllib.request.urlretrieve(link, path)
                    os.startfile(path)
                except Exception as error:
                    print("Update:", error)
                    show("done", "Update failed, try later")

            ask(f"New Lumi {tag.lstrip('vV')} is available ✨", [("Update", update), ("Later", lambda: None)], 0)
        except Exception as error:
            print("Update check:", error)

    threading.Thread(target=work, daemon=True).start()
