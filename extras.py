import ctypes
import datetime as dt
import difflib, glob, json, os, re, subprocess, threading, urllib.parse, urllib.request
import webbrowser, winsound

WORDS = dict(a=1, an=1, one=1, two=2, three=3, four=4, five=5, six=6, seven=7, eight=8, nine=9, ten=10, fifteen=15, twenty=20, thirty=30)


def reply(core, text):
    core.cancel = False
    core.done(text)


def ring(core, title):
    """Dzwoni w petli, az klikniesz Stop albo Snooze."""
    sound = os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Media", "Alarm01.wav")
    winsound.PlaySound(sound, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_LOOP)
    stop = lambda: winsound.PlaySound(None, 0)

    def snooze():
        stop()
        later(core, 300, title)
        core.cancel = False
        core.done("Okay, five more minutes")

    core.ask(title, [("Stop", stop), ("Snooze 5 min", snooze)], 0)


def later(core, seconds, title):
    t = threading.Timer(seconds, ring, (core, title))
    t.daemon = True
    t.start()


def timer(core, n, unit):
    label = f"{n} {unit}{'s' if n != 1 else ''}"
    later(core, n * {"second": 1, "minute": 60, "hour": 3600}[unit], f"⏰ Timer: {label}")
    reply(core, f"Timer set for {label}")


def get(url, **params):
    with urllib.request.urlopen(url + "?" + urllib.parse.urlencode(params), timeout=6) as r:
        return json.load(r)


def installed_apps():
    apps = {}
    for root in (os.environ.get("PROGRAMDATA", ""), os.environ.get("APPDATA", "")):
        for path in glob.glob(os.path.join(root, "Microsoft", "Windows", "Start Menu", "Programs", "**", "*.*"), recursive=True):
            name, ext = os.path.splitext(os.path.basename(path))
            if ext.lower() in (".lnk", ".url", ".appref-ms") and "uninstall" not in name.lower():
                apps[name.lower()] = path
    for path in glob.glob(os.path.join(os.path.expanduser("~"), "Desktop", "*.*")) + glob.glob(os.path.join(os.environ.get("PUBLIC", ""), "Desktop", "*.*")):
        name, ext = os.path.splitext(os.path.basename(path))
        if ext.lower() in (".lnk", ".url", ".exe"):
            apps.setdefault(name.lower(), path)
    try:  # aplikacje ze sklepu Microsoft
        out = subprocess.run(["powershell", "-NoProfile", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json"],
                             capture_output=True, stdin=subprocess.DEVNULL, timeout=15, creationflags=0x08000000).stdout
        for app in json.loads(out.decode("utf-8", "replace")):
            apps.setdefault(app["Name"].lower(), "shell:AppsFolder\\" + app["AppID"])
    except Exception as error:
        print("Get-StartApps:", error)
    return apps


def launch(core, name, target):
    try:
        if target.startswith("shell:"):
            subprocess.Popen(["explorer.exe", target])
        else:
            os.startfile(target)
        core.done(f"Opening {name}")
    except OSError as error:
        print("Open:", error)
        reply(core, f"I couldn't open {name}")


def open_app(core, wanted):
    if wanted in ("these cards", "this card", "this cord", "discard", "the scored"):  # tak slyszy "Discord"
        wanted = "discord"
    apps = installed_apps()
    squash = lambda x: re.sub(r"\W", "", x)
    key = squash(wanted)
    hits = sorted((n for n in apps if key and key in squash(n)), key=len)
    if not hits:
        close = difflib.get_close_matches(key, [squash(n) for n in apps], 2, 0.55)
        hits = [n for n in apps if squash(n) in close][:2]
        sure = False
    else:
        sure = squash(hits[0]) == key or len(hits) == 1 or hits[0].startswith(wanted)
    if sure:
        return launch(core, hits[0], apps[hits[0]])
    if hits:
        options = [(n.title()[:24], lambda n=n: launch(core, n, apps[n])) for n in hits[:2]]
        if len(options) == 1:
            options.append(("Cancel", lambda: None))
        question = "Which one did you mean?"
    else:
        question = f"I can't find {wanted}. Search the web?"
        url = "https://www.google.com/search?q=" + urllib.parse.quote(wanted)
        options = [("Search", lambda: webbrowser.open(url)), ("Cancel", lambda: None)]
    core.ask(question, options, 20)
    reply(core, question)


def match(query, title, artist):
    """Ile slow pasuje, w dowolnej kolejnosci (0..1)."""
    words = lambda x: re.sub(r"[^\w\s]", "", x.lower()).split()
    q, t, a = words(query), words(re.split(r" [-(\[]", title)[0]), words(artist)
    if not q or not t:
        return 0
    hit = lambda w, pool: any(difflib.SequenceMatcher(None, w, x).ratio() > 0.75 for x in pool)
    return (sum(hit(w, t + a) for w in q if w != "by") / len([w for w in q if w != "by"] or q)
            + sum(hit(w, q) for w in t) / len(t)) / 2


def handle(core, command):
    """True = komenda obsluzona tutaj."""
    raw = re.sub(r"^\s*((hey|hi)\W+)?(lumi|loomy|lou me|loo me)\W+", "", command.lower()).strip(" .!?")
    c = core.clean(raw)
    c = re.sub(r"^(can you |could you |please )+|( please)$", "", c)
    c = re.sub(r"\b(on|in|from) spotify\b|\bspotify\b", "", c).strip()
    device = lambda: core.device_id()
    say_ok = lambda text: core.done(text) or True
    if re.match(r"(pause|stop|shut up|be quiet)( the| this)?( music| song| spotify| it)?$|^(turn|switch) (the )?(music|song|spotify) off$|^(turn|switch) off (the )?(music|song|spotify)$", c):
        now = core.sp.current_playback()
        if now and now["is_playing"]:
            core.sp.pause_playback(device_id=device())
        return say_ok("Okay, paused")
    if re.match(r"(resume|unpause|continue|play)( the)?( music| song)?$", c):
        now = core.sp.current_playback()
        if not now or not now["is_playing"]:
            core.play()
        return say_ok("Okay, resuming")
    if re.match(r"(next|skip)( this)?( song| track)?$", c):
        core.sp.next_track(device_id=device())
        return say_ok("Okay, next song")
    if re.match(r"(previous|back|go back)( song| track)?$", c):
        core.sp.previous_track(device_id=device())
        return say_ok("Okay, previous song")
    m = re.match(r"(?:(?:set|change|turn) )?(?:the )?(?:spotify |music )?volume (?:to |at )?(\d{1,3})(?: percent)?$", c)
    if m:
        level = min(100, int(m[1]))
        core.sp.volume(level, device_id=device())
        return say_ok(f"Okay, volume {level} percent")
    if re.match(r"(volume (up|down)|louder|quieter)$", c):
        now = core.sp.current_playback()
        if not now:
            return say_ok("Nothing is playing")
        up = c in ("volume up", "louder")
        level = max(0, min(100, now["device"]["volume_percent"] + (15 if up else -15)))
        core.sp.volume(level, device_id=device())
        return say_ok("Okay, louder" if up else "Okay, quieter")
    if re.search(r"^(repeat|loop)\b.*\b(off)\b|^stop (repeat|loop)", c):
        core.sp.repeat("off", device_id=device())
        core.done("Okay, repeat is off")
        return True
    if re.match(r"(repeat|loop)( (this|the))?( song| track| it)?$|^on repeat$", c):
        core.sp.repeat("track", device_id=device())
        core.done("Okay, this song is on repeat")
        return True
    if re.search(r" (on|and) (repeat|loop)$", c):
        core.on_repeat = True
        try:
            core.handle(re.sub(r" (on|and) (repeat|loop)$", "", c))
            core.sp.repeat("track", device_id=device())
        finally:
            core.on_repeat = False
        return True
    if re.search(r"\b(add|save)\b.*\b(liked|favou?rites)\b|^like (this|the) song", c):
        now = core.sp.current_playback()
        if now and now.get("item"):
            core.sp._put("me/library", uris=now["item"]["uri"])
            core.done(f"💖 Liked: {now['item']['name']}")
        else:
            reply(core, "Nothing is playing")
    elif c.startswith(("queue ", "cue ")):
        track = core.find(c.split(" ", 1)[1].replace(" by ", " "), "track")
        if track:
            core.sp.add_to_queue(track["uri"], device_id=core.device_id())
            core.done(f"Queued: {track['name']}")
        else:
            reply(core, "I can't find that song")
    elif "timer" in c:
        m = re.search(r"(\d+|\b(?:%s)\b)[\s-]*(second|minute|hour)" % "|".join(WORDS), raw)
        if not m:
            core.ask("How long should the timer be?", [("5 minutes", lambda: timer(core, 5, "minute")), ("10 minutes", lambda: timer(core, 10, "minute"))], 20)
            reply(core, "How long should the timer be?")
        else:
            timer(core, int(WORDS.get(m[1], m[1])), m[2])
    elif re.search(r"\bala(r)?m\b", c):
        m = re.search(r"(\d{1,2})(?:[:. ]?(\d{2}))?\s*(a\.?m|p\.?m)?", raw)
        if not m or int(m[1]) > 23 or int(m[2] or 0) > 59:
            return reply(core, "What time? Say: set alarm for seven thirty") or True
        hour, minute = int(m[1]), int(m[2] or 0)
        if m[3]:
            hour = hour % 12 + (12 if m[3].startswith("p") else 0)
        now = dt.datetime.now()
        when = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if when <= now:
            when += dt.timedelta(days=1)
        later(core, (when - now).total_seconds(), f"⏰ Alarm {when:%H:%M}")
        reply(core, f"Alarm set for {when:%H:%M}")
    elif re.match(r"(open|launch|run|start) ", c):
        open_app(core, c.split(" ", 1)[1].removeprefix("the ").removesuffix(" app"))
    elif "what time" in c or c.startswith("whats the time"):
        reply(core, f"It's {dt.datetime.now():%H:%M}")
    elif "weather" in c:
        m = re.search(r"weather (?:is )?(?:like )?(?:in|for) (.+)", c)
        city = re.sub(r" (today|now|right now)$", "", m[1]) if m else "Zamosc"
        found = get("https://geocoding-api.open-meteo.com/v1/search", name=city, count=1).get("results")
        if not found:
            return reply(core, f"I don't know where {city} is") or True
        p = found[0]
        w = get("https://api.open-meteo.com/v1/forecast", latitude=p["latitude"], longitude=p["longitude"],
                current="temperature_2m,precipitation,cloud_cover")["current"]
        sky = "rainy or snowy" if w["precipitation"] > 0 else "cloudy" if w["cloud_cover"] > 60 else "clear"
        reply(core, f"{p['name']}: {round(w['temperature_2m'])} degrees, {sky}")
    elif c in ("not this one", "wrong song", "not that one", "no not this"):
        core.skip += 1
        items = core.sp.search(q=core.last_query, type="track", limit=10)["tracks"]["items"] if core.last_query else []
        if core.skip < len(items):
            t = items[core.skip]
            core.play(uris=[t["uri"]])
            core.done(f"♪ {t['artists'][0]['name']} — {t['name']}")
        else:
            reply(core, "I'm out of guesses")
    elif c.startswith("play ") or re.match(r"(pause|stop|resume|play|continue|next|skip|previous|back|louder|quieter|volume)\b", c):
        return False
    else:
        # bez slowa "play": tytul i wykonawca w dowolnej kolejnosci
        t = core.find(c, "track") if c else None
        if not t or match(c, t["name"], t["artists"][0]["name"]) < 0.75:
            return False
        core.sp.repeat("off", device_id=device())
        core.play(uris=[t["uri"]])
        core.done(f"♪ {t['artists'][0]['name']} — {t['name']}")
    return True


def basic(core, command):
    """Tryb bez Premium: klawisze multimedialne dzialaja z kazdym odtwarzaczem."""
    c = core.clean(re.sub(r"^\s*((hey|hi)\W+)?(lumi|loomy|lou me|loo me)\W+", "", command.lower()))
    for pattern, key, text in ((r"(pause|stop|shut up)", 0xB3, "Okay, paused"), (r"(resume|continue|play)( music)?$", 0xB3, "Okay, resuming"),
                               (r"(next|skip)", 0xB0, "Okay, next song"), (r"(previous|go back|back)", 0xB1, "Okay, previous song"),
                               (r"(louder|volume up)", 0xAF, "Okay, louder"), (r"(quieter|volume down)", 0xAE, "Okay, quieter")):
        if re.match(pattern, c):
            for _ in range(5 if key in (0xAF, 0xAE) else 1):
                ctypes.windll.user32.keybd_event(key, 0, 0, 0)
                ctypes.windll.user32.keybd_event(key, 0, 2, 0)
            return core.done(text)
    if re.search(r"timer|\balarm\b|^(open|launch|run|start) |what time|whats the time|weather", c):
        handle(core, command)
    else:
        core.done("Picking songs needs Spotify Premium")
