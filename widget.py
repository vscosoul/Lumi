import ctypes
import math
import threading
import time
import urllib.request

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QRegion
from PySide6.QtWidgets import QApplication, QWidget

from config import S, palette, save

BUTTONS = {"shuffle": (128, 104, 11), "previous": (163, 104, 14), "toggle": (202, 104, 18), "next": (241, 104, 14), "repeat": (276, 104, 11), "hide": (279, 20, 10)}


class Genie(QWidget):
    """Efekt dzina: obraz widgetu wsysany paskami w strone zegarka."""

    def __init__(self, image, start, screen, reverse, finished):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setGeometry(screen)
        self.image, self.box, self.t = image, start.translated(-screen.topLeft()), 1.0 if reverse else 0.0
        self.target = QPointF(screen.width() - 190, screen.height() - 24)
        self.anim = QVariantAnimation(self, duration=520, startValue=self.t, endValue=1.0 - self.t,
                                      easingCurve=QEasingCurve.InOutSine)
        self.anim.valueChanged.connect(self.step)
        self.anim.finished.connect(lambda: (self.close(), finished()))
        self.show()
        self.anim.start()

    def step(self, value):
        self.t = value
        self.update()

    def row(self, i):
        v = i / self.box.height()
        q = max(0.0, min(1.0, self.t * 1.7 - (1 - v) * 0.7))  # dolne wiersze ruszaja pierwsze
        y0 = self.box.y() + i
        y = y0 + (self.target.y() - y0) * q * q
        span = self.target.y() - self.box.y()
        f = max(0.0, min(1.0, (y - self.box.y()) / span if span else 1.0))
        bend = f * f * (3 - 2 * f) * min(1.0, self.t * 2.5)
        cx = self.box.x() + self.box.width() / 2
        cx += (self.target.x() - cx) * bend
        return cx, y, self.box.width() * (1 - 0.93 * bend)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setOpacity(min(1.0, (1 - self.t) * 4))
        dpr = self.image.devicePixelRatio()
        for i in range(0, self.box.height(), 2):
            cx, y, width = self.row(i)
            height = self.row(i + 2)[1] - y
            if height > 0.05:
                p.drawPixmap(QRectF(cx - width / 2, y, width, height + 0.6), self.image,
                             QRectF(0, i * dpr, self.image.width(), 2 * dpr))


class Player(QWidget):
    loaded = Signal(str, str, bool, bytes, float, int, bool, str)

    def __init__(self, core):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.core, self.busy, self.cache = core, False, ("", b"")
        self.title, self.artist, self.playing, self.progress = "Nothing playing", "Say “Hey Lumi”", False, 0.0
        self.cover, self.hover, self.pressed, self.t, self.fade = QPixmap(), "", "", 0.0, 1.0
        self.duration, self.seeking, self.hold = 0, False, 0.0
        self.shuffle, self.repeat, self.mode_hold = False, "off", 0.0
        self.genie, self.tray_spot = None, None
        self.blocked = 0.0
        self.glow = dict.fromkeys(BUTTONS, 0.0)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setFixedSize(300, 136)
        area = QApplication.primaryScreen().availableGeometry()
        self.move(*S.get("widget_pos", [area.right() - 316, area.top() + 60]))
        self.loaded.connect(self.show_track)
        self.frames = QTimer(self, interval=33, timeout=self.tick)
        self.poll = QTimer(self, interval=6000, timeout=self.refresh)
        self.poll.start()
        if S.get("widget", True):
            self.show()

    def showEvent(self, e):
        self.frames.start()

    def hideEvent(self, e):
        self.frames.stop()

    def toggle(self):
        if self.genie:
            return
        show = not self.isVisible()
        S["widget"] = show
        save()
        ratio = self.devicePixelRatioF()
        image = QPixmap(self.size() * ratio)
        image.setDevicePixelRatio(ratio)
        image.fill(Qt.transparent)
        self.render(image, QPoint(), QRegion(), QWidget.DrawChildren)
        if not show:
            self.hide()

        def finished():
            self.genie = None
            if show:
                self.show()
        self.genie = Genie(image, self.geometry(), self.screen().geometry(), show, finished)
        spot = self.tray_spot() if self.tray_spot else None
        if spot and spot.width() and self.screen().geometry().contains(spot.center()):
            self.genie.target = QPointF(spot.center() - self.screen().geometry().topLeft())

    def tick(self):
        self.t += 0.033
        self.fade = min(1.0, self.fade + 0.07)
        for k in self.glow:
            self.glow[k] += ((self.hover == k) - self.glow[k]) * 0.25
        if self.playing and self.duration and not self.seeking:
            self.progress = min(1.0, self.progress + 33 / self.duration)
        self.hold = max(0.0, self.hold - 0.033)
        self.mode_hold = max(0.0, self.mode_hold - 0.033)
        self.update()

    def hit(self, pos):
        return next((k for k, (x, y, r) in BUTTONS.items() if math.hypot(pos.x() - x, pos.y() - y) <= r + 2), "")

    def on_slider(self, pos):
        return 108 <= pos.x() <= 290 and 57 <= pos.y() <= 80

    def drag(self, pos):
        self.progress = max(0.0, min(1.0, (pos.x() - 114) / 170))

    def mouseMoveEvent(self, e):
        if self.seeking:
            return self.drag(e.position())
        self.hover = self.hit(e.position())
        self.setCursor(Qt.PointingHandCursor if self.hover or self.on_slider(e.position()) else Qt.ArrowCursor)

    def leaveEvent(self, e):
        self.hover = ""

    def mousePressEvent(self, e):
        if self.duration and self.on_slider(e.position()):
            self.seeking = True
            return self.drag(e.position())
        self.pressed = self.hit(e.position())
        if not self.pressed:
            self.windowHandle().startSystemMove()

    def mouseReleaseEvent(self, e):
        if self.seeking:
            self.seeking, self.hold = False, 3.0
            core, ms = self.core(), int(self.progress * (self.duration - 1000))
            if core:
                def seek():
                    try:
                        core.sp.seek_track(max(0, ms), device_id=core.device_id())
                    except Exception as error:
                        print("Player:", error)
                threading.Thread(target=seek, daemon=True).start()
            return
        action, self.pressed = self.pressed, ""
        if not action or action != self.hit(e.position()):
            return
        if action == "hide":
            return self.toggle()
        if S["player"] == "any":
            key = {"previous": 0xB1, "toggle": 0xB3, "next": 0xB0}.get(action)
            if key:
                ctypes.windll.user32.keybd_event(key, 0, 0, 0)
                ctypes.windll.user32.keybd_event(key, 0, 2, 0)
            return
        core = self.core()
        if not core:
            return
        playing = self.playing
        if action == "toggle":
            self.playing = not playing
        if action == "shuffle":
            self.shuffle, self.mode_hold = not self.shuffle, 4.0
        if action == "repeat":
            self.repeat = {"off": "context", "context": "track", "track": "off"}[self.repeat]
            self.mode_hold = 4.0
        shuffle, repeat = self.shuffle, self.repeat

        def work():
            try:
                device = core.device_id()
                if action == "shuffle":
                    core.sp.shuffle(shuffle, device_id=device)
                elif action == "repeat":
                    core.sp.repeat(repeat, device_id=device)
                elif action == "next":
                    core.sp.next_track(device_id=device)
                elif action == "previous":
                    core.sp.previous_track(device_id=device)
                elif playing:
                    core.sp.pause_playback(device_id=device)
                else:
                    core.sp.start_playback(device_id=device)
            except Exception as error:
                print("Player:", error)
        threading.Thread(target=work, daemon=True).start()

    def moveEvent(self, e):
        S["widget_pos"] = [self.x(), self.y()]
        save()

    def refresh(self):
        core = self.core()
        if S["player"] == "any":
            self.title, self.artist = "Basic mode", "Controls any player"
            return
        if not core or not self.isVisible() or self.busy or time.time() < self.blocked:
            return
        self.busy = True

        def work():
            try:
                now = core.sp.current_playback()
                if now and now.get("item"):
                    item = now["item"]
                    url = item["album"]["images"][0]["url"]
                    if url != self.cache[0]:
                        self.cache = (url, urllib.request.urlopen(url, timeout=5).read())
                    self.loaded.emit(item["name"], item["artists"][0]["name"], now["is_playing"], self.cache[1],
                                     (now["progress_ms"] or 0) / item["duration_ms"], item["duration_ms"],
                                     now["shuffle_state"], now["repeat_state"])
            except Exception as error:
                print("Player:", error)
                if "429" in str(error):
                    self.blocked = time.time() + 900
            self.busy = False
        threading.Thread(target=work, daemon=True).start()

    def show_track(self, title, artist, playing, image, progress, duration, shuffle, repeat):
        if not self.mode_hold:
            self.shuffle, self.repeat = shuffle, repeat
        if title != self.title:
            self.fade = 0.0
            self.cover.loadFromData(image)
        self.title, self.artist, self.playing, self.duration = title, artist, playing, duration
        if not self.seeking and not self.hold:  # po przewinieciu Spotify odpowiada z opoznieniem
            self.progress = progress

    def triangle(self, p, x, y, s):
        p.drawPolygon(QPolygonF([QPointF(x - s * 0.7, y - s), QPointF(x + s, y), QPointF(x - s * 0.7, y + s)]))

    def paintEvent(self, e):
        accent, second = QColor(S["accent"]), QColor(S["accent2"])
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        back = QLinearGradient(0, 0, 300, 136)
        for stop, color in ((0, QColor(palette()[0])), (1, QColor(palette()[1]))):
            color.setAlpha(int(S["opacity"] * 0.88))
            back.setColorAt(stop, color)
        edge = QLinearGradient(150 + 150 * math.cos(self.t), 0, 150 - 150 * math.cos(self.t), 136)
        edge.setColorAt(0, accent)
        edge.setColorAt(1, second)
        p.setBrush(back)
        p.setPen(QPen(edge, 1.6))
        p.drawRoundedRect(QRectF(1, 1, 298, 134), 24, 24)

        art = QRectF(14, 24, 88, 88)
        clip = QPainterPath()
        clip.addRoundedRect(art, 18, 18)
        p.save()
        p.setClipPath(clip)
        p.fillRect(art, QColor(accent.red(), accent.green(), accent.blue(), 60))
        p.setOpacity(self.fade)
        if not self.cover.isNull():
            p.drawPixmap(art.toRect(), self.cover)
        p.restore()

        p.setOpacity(0.3 + 0.7 * self.fade)
        for text, y, size, color, bold in ((self.title, 16, 11, palette()[2], True), (self.artist, 37, 9, palette()[3], False)):
            p.setFont(QFont("Segoe UI", size, QFont.DemiBold if bold else QFont.Normal))
            p.setPen(QColor(color))
            p.drawText(QRectF(114, y, 150, 20), Qt.AlignVCenter, p.fontMetrics().elidedText(text, Qt.ElideRight, 150))
        p.setOpacity(1)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 35))
        p.drawRoundedRect(QRectF(114, 68, 170, 4), 1.5, 1.5)
        p.setBrush(edge)
        p.drawRoundedRect(QRectF(114, 68, 170 * self.progress, 4), 2, 2)
        p.setBrush(QColor(palette()[2]))
        knob = 6 if self.seeking else 4.5
        p.drawEllipse(QPointF(114 + 170 * self.progress, 70), knob, knob)
        p.setBrush(edge)
        for i in range(4):  # korektor
            h = 3 + (7 * abs(math.sin(self.t * (4 + i) + i)) if self.playing else 0)
            p.drawRoundedRect(QRectF(22 + i * 5, 100 - h / 2, 2.5, h), 1.2, 1.2)

        for name, (x, y, r) in BUTTONS.items():
            g = self.glow[name]
            r = r * (1 + 0.12 * g) * (0.9 if self.pressed == name else 1)
            fill = QColor(accent)
            fill.setAlpha(int((150 if name == "toggle" else 60) + 80 * g))
            p.setPen(QPen(QColor(255, 210, 235, int(70 + 120 * g)), 1))
            p.setBrush(fill)
            if name != "hide":
                p.drawEllipse(QPointF(x, y), r, r)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(palette()[2]))
            if name in ("shuffle", "repeat"):
                on = self.shuffle if name == "shuffle" else self.repeat != "off"
                color = QColor(second if on else QColor(palette()[2]))
                color.setAlpha(255 if on else 170)
                p.setPen(QPen(color, 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.setBrush(Qt.NoBrush)
                path = QPainterPath()
                if name == "shuffle":
                    for a, b in ((-1, 1), (1, -1)):
                        path.moveTo(x - 6, y + 4 * a)
                        path.cubicTo(x, y + 4 * a, x, y + 4 * b, x + 6, y + 4 * b)
                        path.moveTo(x + 3.5, y + 4 * b - 2.5)
                        path.lineTo(x + 6, y + 4 * b)
                        path.lineTo(x + 3.5, y + 4 * b + 2.5)
                else:
                    path.addRoundedRect(QRectF(x - 6, y - 4, 12, 9), 4, 4)
                    path.moveTo(x, y - 6.5)
                    path.lineTo(x + 2.5, y - 4)
                    path.lineTo(x, y - 1.5)
                p.drawPath(path)
                if name == "repeat" and self.repeat == "track":
                    p.setFont(QFont("Segoe UI", 6, QFont.Bold))
                    p.drawText(QRectF(x - 6, y - 4, 12, 10), Qt.AlignCenter, "1")
                p.setPen(Qt.NoPen)
                p.setBrush(color)
                if on:
                    p.drawEllipse(QPointF(x, y + 16), 1.8, 1.8)
            elif name == "toggle" and self.playing:
                for dx in (-5, 2):
                    p.drawRoundedRect(QRectF(x + dx, y - 7, 3.5, 14), 1.7, 1.7)
            elif name == "toggle":
                self.triangle(p, x + 1, y, 7)
            elif name == "hide":
                p.drawRoundedRect(QRectF(x - 4.5, y - 1, 9, 2), 1, 1)
            else:
                d = 1 if name == "next" else -1
                p.save()
                p.translate(x, y)
                p.scale(d, 1)
                self.triangle(p, -1, 0, 5)
                p.drawRoundedRect(QRectF(4.5, -5, 2.2, 10), 1, 1)
                p.restore()
