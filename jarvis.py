"""Głosowe sterowanie Spotify. Powiedz "Hey Lumi", poczekaj na piknięcie, podaj komendę."""
import asyncio
import base64
import ctypes
import difflib
import hashlib
import json
import os
import re
import shutil
import sys
import threading
import socket
import subprocess
import time
import wave
import webbrowser
import winsound
from collections import deque

import edge_tts
import extras
from config import DATA, S
import comtypes
import numpy as np
import sounddevice as sd
import spotipy
from faster_whisper import WhisperModel
from faster_whisper.vad import VadOptions, get_speech_timestamps
from pycaw.pycaw import AudioUtilities
from spotipy.oauth2 import SpotifyPKCE
from vosk import KaldiRecognizer, Model

REDIRECT_URI = "http://127.0.0.1:8888/callback"
SCOPE = ("user-modify-playback-state user-read-playback-state "
         "playlist-read-private playlist-read-collaborative user-top-read user-library-modify")
WAKE_WORD = "hey lumi"
# model Vosk moze nie znac slowa "lumi", wiec nasluchujemy tez brzmienia
WAKE_VARIANTS = ["hey lumi", "hey lou me", "hey loo me"]  # tu mozesz wpisac inne angielskie haslo
RATE, CHUNK = 16000, 1280
listening = True
ui = lambda kind, text: None  # nakladka podpina sie tutaj
speech = None
favourites = []
force = False  # ustawiane kliknieciem w gwiazdki
answered = False
ask = lambda question, options, seconds: None  # karta z przyciskami
busy = False
cancel = False


def tap():
    """Klik w gwiazdki: zacznij sluchac albo, jesli juz dziala, przerwij."""
    global force, cancel
    if busy:
        cancel = True
        ui("done", "Okay ✨")
    else:
        force = True
HERE = os.path.dirname(os.path.abspath(__file__))
PHRASES = {"what": "Sorry, I didn't get that. Say it again?",
           "missing": "I couldn't find it. Try something else?"}
last_query, skip = "", 0
on_repeat = False


def done(text):
    global answered
    answered = True
    if on_repeat and text.startswith("♪"):
        text += " on repeat"
    ui("done", text)
    if not text.startswith(("I didn't hear", "Okay ✨", "Done", "Let's try")):
        say(spoken(text))


def spoken(text):
    if text.startswith("♪"):
        song = text[2:]
        tail = " on repeat" if song.endswith(" on repeat") else ""
        song = song.removesuffix(" on repeat")
        if " — " in song:
            artist, title = song.split(" — ", 1)
            song = f"{title} by {artist}"
        return f"Okay, I'm playing {song} on Spotify{tail}"
    for start, new in (("💖 Liked: ", "Okay, I added it to your liked songs: "), ("Queued: ", "Okay, added to the queue: "),
                       ("Opening ", "Okay, I'm opening "), ("Timer set", "Okay, timer set"), ("Alarm set", "Okay, alarm set")):
        if text.startswith(start):
            return new + text[len(start):]
    return "".join(ch for ch in text if ch.isascii()).strip()


def say(text):
    if not S["speak"]:
        return
    try:
        name = hashlib.md5((S["voice"] + text).encode()).hexdigest()[:12]
        path = os.path.join(DATA, f"voice_{name}.mp3")
        if not os.path.exists(path):
            asyncio.run(edge_tts.Communicate(text, S["voice"], rate="+5%").save(path))
        mci = ctypes.windll.winmm.mciSendStringW
        alias = f"v{time.monotonic_ns()}"
        mci(f'open "{path}" type mpegvideo alias {alias}', None, 0, None)
        mci(f"play {alias}", None, 0, None)
        state = ctypes.create_unicode_buffer(32)
        while not cancel:
            mci(f"status {alias} mode", state, 32, None)
            if state.value != "playing":
                break
            time.sleep(0.05)
        mci(f"close {alias}", None, 0, None)
    except Exception as error:
        print("Voice error:", error)
CHIME = os.path.join(DATA, "chime.wav")


def make_chime():
    own = os.path.join(HERE, "moj_dzwiek.wav")
    if os.path.exists(own):  # twoj wlasny dzwiek ma pierwszenstwo
        shutil.copyfile(own, CHIME)
        return
    rate = 48000
    t = np.arange(int(rate * 1.2)) / rate
    dry = np.zeros((len(t), 2))
    for freq, start, length in ((784.0, 0.0, 0.13), (1174.66, 0.12, 0.32)):  # dwa tony w gore
        x = t - start
        env = np.where((x >= 0) & (x < length), np.sin(np.pi * np.clip(x / length, 0, 1) ** 0.6) ** 2, 0)
        p = 2 * np.pi * freq * x
        dry += (env * (np.sin(p) + 0.12 * np.sin(2 * p)))[:, None]
    # kolorowa plama akordu i iskierki w tle
    swell = np.sin(np.clip((t - 0.08) / 0.2, 0, 1) * np.pi / 2) ** 2 * np.exp(-np.clip(t - 0.28, 0, None) * 5)
    for note in (293.66, 369.99, 440.00, 554.37, 659.25):
        for side, detune in ((0, 0.996), (1, 1.004)):
            p = 2 * np.pi * note * detune * t
            dry[:, side] += 0.07 * swell * np.sin(p + 0.8 * np.exp(-t * 3) * np.sin(2 * p))
    for note, start, side in ((1479.98, 0.20, 0), (1760.0, 0.26, 1), (2217.46, 0.32, 0), (2637.0, 0.38, 1)):
        x = np.clip(t - start, 0, None)
        dry[:, side] += 0.07 * np.minimum(x / 0.02, 1) * np.exp(-x * 9) * np.sin(2 * np.pi * note * x)
    rng = np.random.default_rng(7)
    ir_t = np.arange(int(rate * 1.2)) / rate
    size = 1 << 18
    sound = dry.copy()
    for side in (0, 1):
        ir = np.convolve(rng.standard_normal(len(ir_t)), np.ones(8) / 8, "same") * np.exp(-ir_t * 6)
        ir /= np.sqrt(np.sum(ir ** 2))
        wet = np.fft.irfft(np.fft.rfft(dry[:, side], size) * np.fft.rfft(ir, size), size)
        sound[:, side] += 0.2 * wet[:len(t)]
    sound *= np.minimum((1.2 - t) / 0.3, 1)[:, None] * 0.4 / np.abs(sound).max()
    with wave.open(CHIME, "wb") as f:
        f.setnchannels(2)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes((sound * 32767).astype(np.int16).tobytes())



def client_id():
    path = os.path.join(DATA, "client_id.txt")
    if os.path.exists(path):
        with open(path) as f:
            return f.read().strip()
    subprocess.run("clip", input=REDIRECT_URI, text=True)
    webbrowser.open("https://developer.spotify.com/dashboard")
    print("Jednorazowo: Create app -> nazwa i opis dowolne -> w Redirect URI wcisnij Ctrl+V")
    print("i Add -> zaznacz Web API -> Save. Potem skopiuj Client ID.")
    value = ""
    while len(value) != 32:
        value = input("Wklej Client ID (prawy przycisk myszy) i Enter: ").strip()
    with open(path, "w") as f:
        f.write(value)
    return value


def callback_page(handler, text):
    try:
        with open(os.path.join(DATA, "lumi.png"), "rb") as f:
            logo = base64.b64encode(f.read()).decode()
    except OSError:
        logo = ""
    ok = "successful" in text
    title = "Spotify połączone z Lumi ✨" if ok else "Nie udało się połączyć"
    info = "Możesz zamknąć tę kartę i powiedzieć „Hey Lumi”." if ok else "Zamknij kartę i uruchom Lumi jeszcze raz."
    handler.wfile.write(f"""<!doctype html><meta charset="utf-8"><title>Lumi</title>
<body style="margin:0;height:100vh;display:grid;place-content:center;text-align:center;background:radial-gradient(circle,#3a102e,#12060f);color:#ffeaf4;font-family:Segoe UI">
<img src="data:image/png;base64,{logo}" width="160" style="margin:auto"><h1>{title}</h1><p>{info}</p><small>Lumi by vscosoul</small>""".encode())


spotipy.oauth2.RequestHandler._write = callback_page
CLIENT_ID = client_id() if S["player"] != "any" else "0" * 32
sp = spotipy.Spotify(retries=0, status_retries=0, status_forcelist=(), auth_manager=SpotifyPKCE(
    client_id=CLIENT_ID, redirect_uri=REDIRECT_URI, scope=SCOPE,
    cache_path=os.path.join(DATA, ".spotify_token")))


def clean(text):
    return re.sub(r"[^\w\s]", "", text.lower()).strip()


def similarity(a, b):
    return difflib.SequenceMatcher(None, clean(a), clean(b)).ratio()


playlist_cache = [0.0, {}]


def my_playlists():
    """Lista playlist z pamieci: Spotify ma limit zapytan."""
    if time.time() - playlist_cache[0] > 600:
        try:
            playlist_cache[1] = fetch_playlists()
        except Exception as error:
            print("Playlisty:", error)
        playlist_cache[0] = time.time()
    return playlist_cache[1]


def fetch_playlists():
    if S["player"] == "any":
        return {}
    found, page = {}, sp.current_user_playlists(limit=50)
    while page:
        for p in page["items"]:
            if p:
                found[p["name"]] = p["uri"]
        page = sp.next(page) if page["next"] else None
    return found


def device_id():
    for attempt in range(2):
        devices = sp.devices()["devices"]
        pcs = [d for d in devices if d["type"] == "Computer"]
        for d in pcs:
            if d["name"].lower() == socket.gethostname().lower():
                return d["id"]
        if pcs:
            return pcs[0]["id"]
        if attempt == 0:
            os.startfile("spotify:")  # Spotify było zamknięte
            time.sleep(6)
    raise RuntimeError("Nie widzę Spotify na laptopie. Otwórz je i włącz cokolwiek.")


def play(**what):
    device = device_id()
    sp.transfer_playback(device, force_play=False)  # budzi uspione Spotify
    time.sleep(0.7)
    sp.start_playback(device_id=device, **what)
    time.sleep(0.3)
    now = sp.current_playback()
    if not now or not now["is_playing"]:
        print("Spotify nie ruszyło. Włącz w nim ręcznie cokolwiek i spróbuj jeszcze raz.")
    else:
        d = now["device"]
        print(f"Gra na: {d['name']} (głośność {d['volume_percent']}%)")


def play_playlist(name):
    lists = my_playlists()
    if not lists:
        return False
    best = max(lists, key=lambda n: similarity(n, name))
    if similarity(best, name) < 0.55:
        return False
    play(context_uri=lists[best])
    done(f"♪ {best}")
    return True


def find(query, kind):
    words = query.split()
    items = sp.search(q=query, type=kind, limit=10)[kind + "s"]["items"]
    if not items and len(words) > 2:  # ostatnie slowo bywa smieciem
        items = sp.search(q=" ".join(words[:-1]), type=kind, limit=10)[kind + "s"]["items"]

    def score(pair):
        place, item = pair
        names = [item["name"]]
        if kind == "track":
            artist = item["artists"][0]["name"]
            names += [f"{item['name']} {artist}", f"{artist} {item['name']}"]
        else:
            artist = item["name"]
        bonus = 0.15 if artist in favourites else 0
        best = max(similarity(n, query) for n in names)
        if kind == "track":
            best = max(best, extras.match(query, item["name"], artist))
        return best + bonus - place * 0.02

    return max(enumerate(items), key=score)[1] if items else None


def play_artist(name):
    close = difflib.get_close_matches(name, [f.lower() for f in favourites], 1, 0.75)
    artist = find(close[0] if close else name, "artist")
    if artist:
        play(context_uri=artist["uri"])
        done(f"♪ {artist['name']}")
    else:
        print("Nie znaleziono")


def play_track(query):
    global last_query, skip
    last_query, skip = query, 0
    track = find(query, "track")
    if track:
        play(uris=[track["uri"]])
        done(f"♪ {track['artists'][0]['name']} — {track['name']}")
        if extras.match(query, track["name"], track["artists"][0]["name"]) < 0.6:
            ask("Is this the song you meant?", [("Yes", lambda: None), ("Try another", lambda: handle("not this one"))], 12)
    else:
        print("Nie znaleziono")


def handle(command):
    if S["player"] == "any":
        extras.basic(sys.modules[__name__], command)
        return
    if extras.handle(sys.modules[__name__], command):
        return
    c = re.sub(r"^(hey |hi )?(lumi|loomy|lou me|loo me)\s*", "", clean(command))
    c = re.sub(r"\s*\b(on|and) (spotify|spotifi)$", "", c)
    if not c:
        return
    if c in ("pause", "stop"):
        sp.pause_playback(device_id=device_id())
    elif c in ("resume", "play", "continue"):
        play()
    elif c in ("next", "skip", "next song"):
        sp.next_track(device_id=device_id())
    elif c in ("previous", "back", "previous song"):
        sp.previous_track(device_id=device_id())
    elif c in ("volume up", "volume down", "louder", "quieter"):
        current = sp.current_playback()
        if current:
            step = 15 if c in ("volume up", "louder") else -15
            volume = current["device"]["volume_percent"] + step
            sp.volume(max(0, min(100, volume)), device_id=device_id())
    elif c.startswith("play "):
        q = c[5:]
        playlist = re.match(r"(?:my )?playlist (.+)|(?:my )?(.+) playlist$", q)
        artist = re.match(r"(?:artist|something by|songs by|music by) (.+)", q)
        if playlist:
            name = playlist.group(1) or playlist.group(2)
            if not play_playlist(name):
                print("Nie masz takiej playlisty:", name)
        elif artist:
            play_artist(artist.group(1))
        elif " by " in q:
            play_track(q.replace(" by ", " "))
        else:
            # sama nazwa: najpierw twoje playlisty, potem wykonawca, potem piosenka
            if any(similarity(n, q) > 0.8 for n in my_playlists()):
                play_playlist(q)
                return
            found = find(q, "artist")
            if found and similarity(found["name"], q) > 0.85:
                play_artist(q)
            else:
                play_track(q)
    else:
        print("Nie rozumiem:", c)


def fade(sessions, start, end):
    for step in range(1, 9):
        level = start + (end - start) * step / 8
        for volume, original in sessions:
            volume.SetMasterVolume(original * level, None)
        time.sleep(0.025)


def duck():
    """Przycisza Spotify i zwraca to, co trzeba potem przywrocic."""
    try:
        comtypes.CoInitialize()
        sessions = [(x.SimpleAudioVolume, x.SimpleAudioVolume.GetMasterVolume())
                    for x in AudioUtilities.GetAllSessions()
                    if x.Process and x.Process.name().lower() in ("spotify.exe", "applemusic.exe", "itunes.exe", "microsoft.media.player.exe")]
        fade(sessions, 1.0, S["duck"])
        return sessions
    except Exception as error:
        print("Nie przyciszono:", error)
        return []


def restart_if_wake(recognizer, data):
    return cancel  # przerywanie glosem wylaczone: falszywe alarmy


def watch(stop):
    recognizer = KaldiRecognizer(speech, RATE, json.dumps(WAKE_VARIANTS + ["[unk]"]))
    with sd.InputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=CHUNK) as stream:
        while not stop.is_set():
            if restart_if_wake(recognizer, stream.read(CHUNK)[0][:, 0]):
                break


def record(stream):
    options = VadOptions(min_silence_duration_ms=300, speech_pad_ms=100)
    again = KaldiRecognizer(speech, RATE, json.dumps(WAKE_VARIANTS + ["[unk]"]))
    frames = []
    for i in range(int(7 * RATE / CHUNK)):
        frames.append(stream.read(CHUNK)[0][:, 0])
        if cancel or restart_if_wake(again, frames[-1]):
            break
        if i % 3 == 2:
            audio = np.concatenate(frames).astype(np.float32) / 32768
            voice = get_speech_timestamps(audio, options)
            if voice and len(audio) - voice[-1]["end"] > 0.7 * RATE:
                break
            if not voice and i > 45:
                break
    return np.concatenate(frames).astype(np.float32) / 32768


def main():
    global speech
    make_chime()
    print("Ładuję modele (za pierwszym razem chwilę to potrwa)...")
    speech = Model(lang="en-us")
    wake = KaldiRecognizer(speech, RATE, json.dumps(WAKE_VARIANTS + ["[unk]"]))
    whisper = WhisperModel("small.en", device="cpu", compute_type="int8", cpu_threads=4)
    names = ", ".join(list(my_playlists())[:30])
    try:
        if S["player"] != "any": favourites.extend(a["name"] for a in sp.current_user_top_artists(limit=40)["items"])
    except Exception as error:
        print("Brak ulubionych:", error)
    hints = ", ".join(favourites[:30] + list(my_playlists())[:20])
    ui("done", "Ready. Say “Hey Lumi” ✨")
    print('Gotowe. Powiedz "Hey Lumi". Zamknięcie: Ctrl+C')

    global force, answered, busy, cancel
    retry = False
    quieted = []
    checker = WhisperModel("tiny.en", device="cpu", compute_type="int8", cpu_threads=4)
    recent = deque(maxlen=30)  # ostatnie ok. 2,4 s dzwieku

    def really_called():
        try:
            now = sp.current_playback() if S["player"] != "any" else None
            if now and now["is_playing"]:
                print("Gra muzyka: wywolanie bez dodatkowego sprawdzania")
                return True
        except Exception as error:
            print("Blad:", error)
        audio = np.concatenate(recent).astype(np.float32) / 32768
        audio = audio * min(0.9 / (np.abs(audio).max() + 1e-6), 8)
        segments, _ = checker.transcribe(audio, language="en", vad_filter=True, beam_size=1)
        heard = clean(" ".join(x.text for x in segments))
        ok = re.search(r"\b(lumi|lumy|lumie|loomy|loomi|lou ?me|loo ?me|lumia|looming|lou mi)\b", heard) is not None
        print("Sprawdzam wywolanie:", heard or "(cisza)", "->", "TAK" if ok else "NIE")
        return ok
    while True:
        mics = [i for i, d in enumerate(sd.query_devices()) if d["name"] == S["mic"] and d["max_input_channels"]]
        sd.default.device = (mics[0] if mics else None, None)
        with sd.InputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=CHUNK) as stream:
            while not (retry or force):
                data = stream.read(CHUNK)[0][:, 0]
                recent.append(data)
                if not listening or not S["wake_word"]:
                    continue
                done_part = wake.AcceptWaveform(data.tobytes())
                heard_now = wake.Result() if done_part else wake.PartialResult()
                if any(v in heard_now for v in WAKE_VARIANTS):
                    for _ in range(3):  # dograj koncowke slowa
                        recent.append(stream.read(CHUNK)[0][:, 0])
                    if really_called():
                        break
                    wake.Reset()
            asked_again, retry, force = retry, False, False
            busy, cancel = True, False
            ui("wake", "Listening…")
            winsound.PlaySound(CHIME, winsound.SND_FILENAME | winsound.SND_ASYNC)
            quieted = quieted or duck()  # cicho az do konca rozmowy
            audio = record(stream)
        stop = threading.Event()
        watcher = threading.Thread(target=watch, args=(stop,), daemon=True)
        watcher.start()
        problem = None
        try:
            audio = audio * min(0.9 / (np.abs(audio).max() + 1e-6), 8)  # podglasnia cichy glos
            segments, _ = whisper.transcribe(
                audio, language="en", vad_filter=True, beam_size=5, hotwords="open Discord, Steam, League of Legends, " + hints)
            command = " ".join(s.text for s in segments).strip()
            print("Słyszę:", command)
            ui("wake", "On it…")
            answered = False
            c = re.sub(r"^(hey |hi )?(lumi|loomy|lou me|loo me)\s*", "", clean(command))
            if cancel:
                done("Okay ✨")
            elif c:
                handle(command)
            else:
                done("I didn't hear anything 🥺")  # cisza: bez gadania
            if not answered:
                if re.match(r"(next|skip|previous|back|pause|stop|resume|continue|louder|quieter|volume)\b", c) or c == "play":
                    done("Done ✨")
                else:
                    problem = "missing" if c.startswith("play ") else "what"
        except Exception as error:
            print("Błąd:", error)
            done("Spotify limit reached, try later 💔" if "429" in str(error) else "Lumi needs Spotify Premium 💔" if "403" in str(error) or "premium" in str(error).lower() else "Something went wrong 🙄")
        if problem:
            ui("wake", "Couldn't find that 🥺" if problem == "missing" else "Didn't catch that 🥺")
            if asked_again:
                done("Let's try later ✨")
                fade(quieted, S["duck"], 1.0)
                quieted = []
            else:
                say(PHRASES[problem])
                retry = not cancel
                if cancel:
                    fade(quieted, S["duck"], 1.0)
                    quieted = []
        else:
            fade(quieted, S["duck"], 1.0)
            quieted = []
            if not force:
                time.sleep(1.5)  # zeby muzyka nie budzila jej od razu
        stop.set()
        watcher.join()
        busy = retry
        wake.Reset()


if __name__ == "__main__":
    main()
