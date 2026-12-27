"""Szklana nakladka Lumi nad paskiem zadan."""
import ctypes
import math
import os
import sys
import threading
import webbrowser

os.makedirs(os.path.join(os.environ["APPDATA"], "Lumi"), exist_ok=True)
mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "LumiByVscosoul")
if ctypes.windll.kernel32.GetLastError() == 183:
    sys.exit()

HERE = os.path.dirname(os.path.abspath(__file__))
sys.stdout = sys.stderr = open(os.path.join(os.environ["APPDATA"], "Lumi", "log.txt"), "w", encoding="utf-8", buffering=1)

from PySide6.QtCore import QPropertyAnimation, QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QConicalGradient, QFont, QIcon, QLinearGradient,
                           QPainter, QPainterPath, QPen, QPixmap,
                           QRadialGradient)
from PySide6.QtWidgets import (QHBoxLayout, QApplication, QDialog, QLabel, QLineEdit, QMenu, QPushButton,
                               QSystemTrayIcon, QVBoxLayout, QWidget)


from config import S, palette, save
from settings import Settings
from widget import Player
import icon
import updater


class Bridge(QObject):
    event = Signal(str, str)
    ask = Signal(str, object, int)


class Overlay(QWidget):
    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.resize(600, 130)
        self.text, self.t, self.slide, self.alpha, self.target = "", 0.0, 0.0, 0.0, 0
        self.timer = QTimer(self, timeout=self.tick)
        self.hider = QTimer(self, singleShot=True, timeout=lambda: setattr(self, "target", 0))

    def state(self, kind, text):
        self.text = text
        self.target = 1
        self.hider.start(2000 if kind == "done" else 15000)
        area = QApplication.primaryScreen().availableGeometry()
        self.move(area.center().x() - 300, area.bottom() - 140)
        self.show()
        self.setCursor(Qt.PointingHandCursor)
        self.timer.start(16)

    def tick(self):
        self.t += 0.016
        self.alpha += (self.target - self.alpha) * 0.14
        self.slide += ((1 if self.text else 0) - self.slide) * 0.12
        if not self.target and self.alpha < 0.02:
            self.timer.stop()
            self.hide()
        self.setWindowOpacity(self.alpha)
        self.update()

    def mousePressEvent(self, event):
        d = event.position() - self.hot
        if math.hypot(d.x(), d.y()) < 36:
            talk()

    def star(self, p, x, y, r):
        path = QPainterPath(QPointF(x, y - r))
        for ex, ey in ((x + r, y), (x, y + r), (x - r, y), (x, y - r)):
            path.quadTo(QPointF(x, y), QPointF(ex, ey))
        g = QLinearGradient(x - r, y - r, x + r, y + r)
        for stop, color in ((0, "#fff1d6"), (0.5, S["accent"]), (1, S["accent2"])):
            g.setColorAt(stop, QColor(color))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawPath(path)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rise = (1 - self.alpha) * 16
        box = QRectF(30, 22 + rise, 540, 84)
        for i in range(14, 0, -2):  # poswiata
            p.setPen(QPen(QColor(*QColor(S["accent"]).getRgb()[:3], 26 - i), i * 1.6))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box, 42, 42)
        fill = QLinearGradient(box.topLeft(), box.bottomRight())
        fill.setColorAt(0, QColor(*QColor(palette()[0]).getRgb()[:3], S["opacity"]))
        fill.setColorAt(1, QColor(*QColor(palette()[1]).getRgb()[:3], S["opacity"]))
        edge = QConicalGradient(box.center(), -self.t * 70)
        for stop, color in ((0, S["accent"]), (0.3, S["accent2"]), (0.6, S["background"]), (1, S["accent"])):
            edge.setColorAt(stop, QColor(color))
        p.setBrush(fill)
        p.setPen(QPen(edge, 1.8))
        p.drawRoundedRect(box, 42, 42)

        x = box.center().x() + (box.left() + 46 - box.center().x()) * self.slide
        y = box.center().y()
        pulse = 1 + 0.12 * math.sin(self.t * 5)
        self.hot = QPointF(x, y)
        self.star(p, x - 4, y + 2, 20 * pulse)
        self.star(p, x + 15, y - 14, 9 * (2 - pulse))
        self.star(p, x + 13, y + 17, 5.5 * pulse)

        if self.text:
            color = QColor(palette()[2])
            color.setAlphaF(max(0.0, min(1.0, self.slide)))
            p.setPen(color)
            p.setFont(QFont("Segoe UI Variable Display", 12))
            area = QRectF(box.left() + 90, box.top() + 8, box.width() - 116, box.height() - 16)
            text = p.fontMetrics().elidedText(self.text, Qt.ElideLeft, int(area.width() * 1.8))
            p.drawText(area, Qt.AlignVCenter | Qt.TextWordWrap, text)


app = QApplication(sys.argv)
app.setQuitOnLastWindowClosed(False)
ORB = QPixmap(icon.install())
overlay, bridge = Overlay(), Bridge()
bridge.event.connect(overlay.state)
jarvis = None
cards = []


class Card(QWidget):
    """Pytanie z dwoma przyciskami nad paskiem Lumi."""

    def __init__(self, question, options, seconds):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(380, 128)
        column = QVBoxLayout(self)
        column.setContentsMargins(22, 16, 22, 16)
        text = QLabel(question)
        text.setWordWrap(True)
        text.setAlignment(Qt.AlignCenter)
        text.setStyleSheet(f"color:{palette()[2]};font:11pt 'Segoe UI'")
        column.addWidget(text)
        row = QHBoxLayout()
        for label, action in options:
            button = QPushButton(label)
            button.setCursor(Qt.PointingHandCursor)
            button.setStyleSheet(f"QPushButton{{background:{S['accent']};color:white;border:0;border-radius:15px;padding:8px;font:bold 10pt 'Segoe UI'}}QPushButton:hover{{background:{S['accent2']};color:#2b1426}}")
            button.clicked.connect(lambda _, a=action: self.choose(a))
            row.addWidget(button)
        column.addLayout(row)
        area = QApplication.primaryScreen().availableGeometry()
        self.move(area.center().x() - 190, area.bottom() - 270 - 134 * len(cards))
        self.setWindowOpacity(0)
        self.fade = QPropertyAnimation(self, b"windowOpacity", self, duration=260, startValue=0.0, endValue=1.0)
        self.fade.start()
        self.show()
        if seconds:
            QTimer.singleShot(seconds * 1000, self.dismiss)

    def choose(self, action):
        self.dismiss()

        def work():
            try:
                if jarvis:
                    jarvis.cancel = False
                action()
            except Exception as error:
                print("Card:", error)
        threading.Thread(target=work, daemon=True).start()

    def dismiss(self):
        if self in cards:
            cards.remove(self)
            self.close()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        fill = QColor(palette()[0])
        fill.setAlpha(max(S["opacity"], 230))
        p.setBrush(fill)
        p.setPen(QPen(QColor(S["accent"]), 1.8))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 28, 28)


def show_card(question, options, seconds):
    cards.append(Card(question, options, seconds))


bridge.ask.connect(show_card)


class Welcome(QDialog):
    """Zaokraglone, animowane okno laczenia ze Spotify."""

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.t = 0.0
        self.setWindowOpacity(0)
        self.timer = QTimer(self, interval=16, timeout=self.tick)
        self.timer.start()

    def tick(self):
        self.t += 0.016
        self.setWindowOpacity(min(1.0, self.t * 2.5))
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        box = QRectF(2, 2, w - 4, h - 4)
        fill = QLinearGradient(0, 0, w, h)
        fill.setColorAt(0, QColor(62, 18, 52, 244))
        fill.setColorAt(1, QColor(18, 6, 24, 244))
        edge = QConicalGradient(box.center(), -self.t * 60)
        for stop, color in ((0, "#ff6fb5"), (0.3, "#f6d29a"), (0.65, "#7b3fb0"), (1, "#ff6fb5")):
            edge.setColorAt(stop, QColor(color))
        p.setBrush(fill)
        p.setPen(QPen(edge, 2.2))
        p.drawRoundedRect(box, 30, 30)
        p.setPen(Qt.NoPen)
        for i in range(16):  # unoszace sie drobinki
            x = 20 + (i * 97) % (w - 40) + 6 * math.sin(self.t + i)
            y = h - 20 - (self.t * (9 + i % 5 * 4) + i * 53) % (h - 40)
            p.setBrush(QColor(255, 190, 225, int(40 + 70 * abs(math.sin(self.t * 1.6 + i)))))
            p.drawEllipse(QPointF(x, y), 1.6 + i % 3 * 0.6, 1.6 + i % 3 * 0.6)
        size = 112 * (1 + 0.035 * math.sin(self.t * 2.4))
        center = QPointF(w / 2, 84 + 4 * math.sin(self.t * 1.5))
        glow = QRadialGradient(center, 100)
        glow.setColorAt(0, QColor(255, 90, 180, int(90 + 40 * math.sin(self.t * 2.4))))
        glow.setColorAt(1, QColor(255, 90, 180, 0))
        p.setBrush(glow)
        p.drawEllipse(center, 100, 100)
        p.drawPixmap(QRectF(center.x() - size / 2, center.y() - size / 2, size, size), ORB, QRectF(ORB.rect()))

    def mousePressEvent(self, event):
        self.windowHandle().startSystemMove()


def first_run():
    """Kazdy uzytkownik laczy wlasne Spotify (tylko raz)."""
    path = os.path.join(os.environ["APPDATA"], "Lumi", "client_id.txt")
    if os.path.exists(path) or S["player"] == "any":
        return
    box = Welcome()
    box.setWindowTitle("Lumi by vscosoul")
    box.setWindowIcon(QIcon(ORB))
    box.setStyleSheet("QLabel{color:#ffeaf4;font:10pt 'Segoe UI'}"
                      "QLineEdit{background:#3a102e;color:white;border:1px solid #ff6fb5;border-radius:10px;padding:8px}"
                      "QPushButton{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #ff4fa3,stop:1 #a65bd6);color:white;border:0;border-radius:14px;padding:11px;font:bold 10pt 'Segoe UI'}"
                      "QPushButton:hover{background:#ff76bb} QPushButton:pressed{background:#d93f8a}"
                      "QPushButton:disabled{background:#4a2742;color:#a9899f} QPushButton#close{background:transparent;color:#f3bcd8;padding:2px}")
    form = QVBoxLayout(box)
    form.setContentsMargins(34, 14, 34, 20)
    form.setSpacing(12)

    def label(text):
        item = QLabel(text)
        item.setAlignment(Qt.AlignCenter)
        item.setWordWrap(True)
        form.addWidget(item)
        return item

    close = QPushButton("✕")
    close.setObjectName("close")
    close.setAutoDefault(False)
    close.clicked.connect(box.reject)
    form.addWidget(close, alignment=Qt.AlignRight)
    form.addSpacing(120)  # miejsce na animowana ikonke
    label("<h2>Łączysz Spotify z Lumi, zgadzasz się?</h2>")
    label("Potrzebujesz Spotify Premium. Jednorazowo:<br>1. Otwórz stronę przyciskiem niżej i kliknij <b>Create app</b>.<br>"
          "2. Nazwa: <b>Lumi</b>, opis dowolny.<br>3. Redirect URI: <b>Ctrl+V</b> i <b>Add</b>.<br>"
          "4. Zaznacz <b>Web API</b>, zaakceptuj warunki, <b>Save</b>.<br>5. Skopiuj <b>Client ID</b> i wklej tutaj.")
    open_page = QPushButton("Otwórz stronę Spotify")
    field = QLineEdit()
    field.setPlaceholderText("Client ID")
    agree = QPushButton("Zgadzam się, połącz ✨")
    agree.setEnabled(False)

    def dashboard():
        app.clipboard().setText("http://127.0.0.1:8888/callback")
        webbrowser.open("https://developer.spotify.com/dashboard")

    open_page.clicked.connect(dashboard)
    field.textChanged.connect(lambda v: agree.setEnabled(len(v.strip()) == 32))
    agree.clicked.connect(box.accept)
    basic = QPushButton("Nie mam Premium: tryb podstawowy")

    def use_basic():
        S["player"] = "any"
        save()
        box.accept()

    basic.clicked.connect(use_basic)
    for item in (open_page, field, agree, basic):
        if isinstance(item, QPushButton):
            item.setAutoDefault(False)
        form.addWidget(item)
    label("<small>v1.6 by vscosoul</small>")
    box.resize(460, 600)
    result = box.exec()
    box.timer.stop()
    if result != QDialog.Accepted:
        sys.exit()
    if S["player"] == "any":
        return
    with open(path, "w") as f:
        f.write(field.text().strip())


def listen():
    global jarvis
    try:
        import jarvis as module
        jarvis = module
        module.ui = bridge.event.emit
        module.ask = bridge.ask.emit
        module.main()
    except BaseException as error:
        print("Blad:", repr(error))
        premium = "403" in str(error) or "premium" in str(error).lower()
        bridge.event.emit("done", "Lumi needs Spotify Premium 💔" if premium else "Something broke. Check log.txt")


def talk():
    if jarvis:
        jarvis.tap()


def toggle(on):
    if jarvis:
        jarvis.listening = on


STARS = os.path.join(os.environ["APPDATA"], "Lumi", "stars.png")
icon.stars().save(STARS)
tray = QSystemTrayIcon(QIcon(STARS))
menu = QMenu()
menu.addAction("Talk", talk)
mic = menu.addAction("Microphone")
mic.setCheckable(True)
mic.setChecked(True)
mic.toggled.connect(toggle)
panel = Settings()
panel.tray_spot = lambda: tray.geometry()
menu.addAction("Settings", panel.toggle)
player = Player(lambda: jarvis)
player.tray_spot = lambda: tray.geometry()
menu.addAction("Mini player", player.toggle)
menu.addAction("Quit", app.quit)
tray.setContextMenu(menu)
tray.setToolTip("Lumi")
tray.activated.connect(lambda why: why == QSystemTrayIcon.Trigger and player.toggle())
tray.show()
f8_down = False


def poll_f8():
    global f8_down
    down = bool(ctypes.windll.user32.GetAsyncKeyState(0x77) & 0x8000)  # F8
    if down and not f8_down and jarvis and not jarvis.busy:
        talk()
    f8_down = down


hotkey = QTimer(interval=40, timeout=poll_f8)
hotkey.start()
first_run()
threading.Thread(target=listen, daemon=True).start()
overlay.state("done", "Waking up… ✨")
updater.check(bridge.ask.emit, bridge.event.emit)
sys.exit(app.exec())
