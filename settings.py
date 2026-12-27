import sounddevice as sd
from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QRegion
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QComboBox, QHBoxLayout, QLabel,
                               QPushButton, QSlider, QVBoxLayout, QWidget)
from config import S, palette, save
from widget import Genie

THEMES = {"Rose": ("#ff6fb5", "#f6d29a", "#3a102e"), "Lemon": ("#e8ac00", "#ff8a3d", "#33280a"),
          "Ocean": ("#3d9bff", "#7ef0e0", "#0c1d3a"), "Forest": ("#2fa66a", "#c9e27a", "#0b2a1d"),
          "Lavender": ("#a678ff", "#ff9ee0", "#20123d"), "Cherry": ("#f0445f", "#ffb38a", "#360c14")}
VOICES = [("Aria · woman", "en-US-AriaNeural"), ("Jenny · warm woman", "en-US-JennyNeural"),
          ("Sonia · British woman", "en-GB-SoniaNeural"), ("Andrew · young man", "en-US-AndrewNeural"),
          ("Guy · man", "en-US-GuyNeural"), ("Christopher · older, deep", "en-US-ChristopherNeural"),
          ("Ryan · British man", "en-GB-RyanNeural")]


class Switch(QAbstractButton):
    def __init__(self, on):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(on)
        self.setFixedSize(42, 22)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(S["accent"]) if self.isChecked() else QColor(128, 128, 128, 110))
        p.drawRoundedRect(self.rect(), 11, 11)
        p.setBrush(QColor("white"))
        p.drawEllipse(QRectF(22 if self.isChecked() else 2, 2, 18, 18))


class Swatch(Switch):
    def __init__(self, color):
        super().__init__(False)
        self.color = color
        self.setFixedSize(34, 34)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.isChecked() or self.underMouse():
            p.setPen(QPen(QColor(self.color), 2))
            p.drawEllipse(QRectF(2, 2, 30, 30))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self.color))
        p.drawEllipse(QRectF(6, 6, 22, 22))


class Settings(QWidget):
    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.genie, self.tray_spot = None, None
        self.setFixedWidth(360)
        col = QVBoxLayout(self)
        col.setContentsMargins(26, 18, 26, 14)
        col.setSpacing(7)
        col.addWidget(QLabel("<h2>✨ Lumi settings</h2>"))

        themes, group = QHBoxLayout(), QButtonGroup(self)
        for name, colors in THEMES.items():
            swatch = Swatch(colors[0])
            swatch.setToolTip(name)
            swatch.setChecked(colors[0] == S["accent"])
            swatch.clicked.connect(lambda _, c=colors: self.theme(c))
            group.addButton(swatch)
            themes.addWidget(swatch)
        col.addWidget(QLabel("Theme"))
        col.addLayout(themes)

        def switch(text, on, action):
            row = QHBoxLayout()
            row.addWidget(QLabel(text))
            row.addStretch()
            button = Switch(on)
            button.toggled.connect(action)
            row.addWidget(button)
            col.addLayout(row)

        switch("Light mode", S["light"], lambda v: self.put("light", v))
        switch("Spoken replies", S["speak"], lambda v: self.put("speak", v))
        switch("“Hey Lumi” wake by voice", S["wake_word"], lambda v: self.put("wake_word", v))
        hint = QLabel("When this is off, call Lumi with F8.")
        hint.setObjectName("hint")
        col.addWidget(hint)

        for text, key, low, high, scale in (("Opacity", "opacity", 90, 255, 1), ("Music volume while listening", "duck", 0, 100, 100)):
            slider = QSlider(Qt.Horizontal)
            slider.setRange(low, high)
            slider.setValue(int(S[key] * scale))
            slider.valueChanged.connect(lambda v, k=key, n=scale: self.put(k, v / n if n > 1 else v))
            col.addWidget(QLabel(text))
            col.addWidget(slider)

        mics = [(d["name"], d["name"]) for d in sd.query_devices() if d["max_input_channels"] and d["hostapi"] == 0]
        players = [("Spotify Premium", "spotify"), ("Any player · basic controls", "any")]
        for text, key, items in (("Voice", "voice", VOICES), ("Microphone", "mic", [("System default", "")] + mics),
                                 ("Player (restart Lumi after change)", "player", players)):
            combo = QComboBox()
            for label, value in items:
                combo.addItem(label, value)
            combo.setCurrentIndex(max(0, combo.findData(S[key])))
            combo.currentIndexChanged.connect(lambda _, k=key, w=combo: self.put(k, w.currentData()))
            col.addWidget(QLabel(text))
            col.addWidget(combo)

        done = QPushButton("Done")
        done.clicked.connect(self.toggle)
        col.addWidget(done)
        version = QLabel("Lumi v1.6 by vscosoul")
        version.setObjectName("hint")
        version.setAlignment(Qt.AlignCenter)
        col.addWidget(version)
        self.restyle()
        self.adjustSize()

    def theme(self, colors):
        S["accent"], S["accent2"], S["background"] = colors
        save()
        self.restyle()

    def put(self, key, value):
        S[key] = value
        save()
        self.restyle()

    def restyle(self):
        a = S["accent"]
        bg, bg2, text, sub = palette()
        self.setStyleSheet(
            f"QLabel{{color:{text};font:10pt 'Segoe UI'}} QLabel#hint{{color:{sub};font:8pt 'Segoe UI'}}"
            f"QPushButton{{background:{a};color:white;border:0;border-radius:14px;padding:8px;font:bold 10pt 'Segoe UI'}}"
            f"QComboBox{{background:{bg2};color:{text};border:1px solid {a};border-radius:10px;padding:4px 10px}}"
            f"QComboBox::drop-down{{border:0}} QComboBox QAbstractItemView{{background:{bg2};color:{text};selection-background-color:{a}}}"
            f"QSlider::groove:horizontal{{height:6px;border-radius:3px;background:rgba(128,128,128,80)}}"
            f"QSlider::sub-page:horizontal{{border-radius:3px;background:{a}}}"
            f"QSlider::handle:horizontal{{width:14px;height:14px;margin:-5px 0;border-radius:8px;background:white;border:1px solid {a}}}")
        self.update()

    def toggle(self):
        """Otwiera i zamyka z ta sama animacja co widget."""
        if self.genie:
            return
        show = not self.isVisible()
        screen = self.screen().geometry()
        if show:
            self.move(screen.center() - self.rect().center())
        ratio = self.devicePixelRatioF()
        image = QPixmap(self.size() * ratio)
        image.setDevicePixelRatio(ratio)
        image.fill(Qt.transparent)
        self.render(image, QPoint(), QRegion())
        if not show:
            self.hide()

        def finished():
            self.genie = None
            if show:
                self.show()

        self.genie = Genie(image, self.geometry(), screen, show, finished)
        spot = self.tray_spot() if self.tray_spot else None
        if spot and spot.width():
            self.genie.target = (spot.center() - screen.topLeft()).toPointF()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        fill = QColor(palette()[0])
        fill.setAlpha(max(S["opacity"], 225))
        p.setBrush(fill)
        p.setPen(QPen(QColor(S["accent"]), 2))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 28, 28)

    def mousePressEvent(self, e):
        self.windowHandle().startSystemMove()
