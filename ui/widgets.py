from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from ui.style import icon


def box(horizontal=False, margin=0, gap=10, style=""):
    w = QFrame()
    w.setObjectName(style)
    layout = (QHBoxLayout if horizontal else QVBoxLayout)(w)
    layout.setContentsMargins(margin, margin, margin, margin)
    layout.setSpacing(gap)
    return w


def add(parent, *children):
    for w in children:
        if w is None:
            parent.layout().addStretch()
        elif isinstance(w, tuple):
            parent.layout().addWidget(*w)
        else:
            parent.layout().addWidget(w)
    return parent


def row(*children, gap=9):
    return add(box(True, gap=gap), *children)


def label(text, style="", wrap=False):
    w = QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(style)
    w.setWordWrap(wrap)
    return w


def button(text, action, style="", symbol=None):
    w = QPushButton(text)
    w.setObjectName(style)
    if symbol:
        w.setIcon(icon(symbol))
    if action:
        w.clicked.connect(lambda: action())
    w.setCursor(Qt.PointingHandCursor)
    return w


def tool(name, tip, action, size=39):
    w = button("", action, "tool", name)
    w.setFixedSize(size, size)
    w.setToolTip(tip)
    w.setAccessibleName(tip)
    w.setIconSize(QSize(21, 21))
    return w


def combo(items, index=0, action=None):
    w = QComboBox()
    w.addItems(items)
    w.setCurrentIndex(index)
    w.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
    if action:
        w.currentIndexChanged.connect(action)
    return w


def scroll(w):
    s = QScrollArea()
    w.setObjectName("rail")
    s.setWidgetResizable(True)
    s.setWidget(w)
    s.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    return s


def control(parent, title, value, low=0, high=100, action=None, suffix="%"):
    n = label(str(value) + suffix, "muted")
    w = QSlider(Qt.Horizontal)
    w.setRange(low, high)
    w.setValue(value)
    w.valueChanged.connect(lambda v: n.setText(str(v) + suffix))
    if action:
        w.valueChanged.connect(action)
    add(parent, row(label(title), None, n), w)
    return w


def choose(parent, initial):
    c = QColorDialog.getColor(QColor(initial), parent)
    return c.name() if c.isValid() else initial


class Field(QWidget):
    picked = Signal(float, float)

    def __init__(self, hue=False):
        super().__init__()
        self.hue = hue
        self.h, self.s, self.v = 0.42, 0.58, 0.94
        self.setFixedHeight(24 if hue else 155)
        self.setCursor(Qt.CrossCursor)

    def paintEvent(self, e):
        w, h = self.width(), self.height()
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            g = QLinearGradient(0, 0, w, 0)
            if self.hue:
                for i in range(7):
                    g.setColorAt(i / 6, QColor.fromHsvF(i / 6, 1, 1))
                p.setBrush(g)
                p.drawRoundedRect(0, 6, w, 12, 6, 6)
                x, y = self.h * w, 12
            else:
                g.setColorAt(0, Qt.white)
                g.setColorAt(1, QColor.fromHsvF(self.h, 1, 1))
                p.setBrush(g)
                p.drawRoundedRect(self.rect(), 9, 9)
                g = QLinearGradient(0, 0, 0, h)
                g.setColorAt(0, QColor(0, 0, 0, 0))
                g.setColorAt(1, Qt.black)
                p.setBrush(g)
                p.drawRoundedRect(self.rect(), 9, 9)
                x, y = self.s * w, (1 - self.v) * h
            p.setBrush(Qt.NoBrush)
            for c, t in [("#222222", 4), ("#ffffff", 2)]:
                p.setPen(QPen(QColor(c), t))
                p.drawEllipse(
                    round(max(9, min(w - 9, x))) - 7,
                    round(max(9, min(h - 9, y))) - 7,
                    14,
                    14,
                )

    def mousePressEvent(self, e):
        self.mouseMoveEvent(e)

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.LeftButton:
            self.picked.emit(
                max(0, min(1, e.position().x() / self.width())),
                max(0, min(1, e.position().y() / self.height())),
            )


class Picker(QFrame):
    changed = Signal(tuple)

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        self.sv = Field()
        self.hue = Field(True)
        self.sv.picked.connect(lambda x, y: self.hsv(self.sv.h, x, 1 - y))
        self.hue.picked.connect(lambda x, y: self.hsv(x, self.sv.s, self.sv.v))
        self.code = QLineEdit()
        self.code.setMaxLength(7)
        self.code.editingFinished.connect(self.from_hex)
        self.chip = button("", lambda: self.set(QColor(choose(self, self.color))))
        self.chip.setFixedWidth(40)
        self.model = combo(["RGB", "HSV"], 0, lambda _: self.refresh())
        self.model.setFixedWidth(83)
        self.fields = [QLineEdit() for _ in range(3)]
        for field in self.fields:
            field.setMaxLength(3)
            field.editingFinished.connect(self.from_fields)
        add(
            self,
            self.sv,
            self.hue,
            row(self.chip, self.code, self.model),
            row(*self.fields),
        )
        self.set(QColor("#65efad"))

    def from_hex(self):
        c = QColor("#" + self.code.text().lstrip("#"))
        if c.isValid():
            self.set(c)
        else:
            self.refresh()

    def from_fields(self):
        try:
            values = list(map(lambda f: int(f.text()), self.fields))
            hsv = self.model.currentIndex()
            limits = [359, 100, 100] if hsv else [255] * 3
            if all(0 <= v <= m for v, m in zip(values, limits)):
                if hsv:
                    self.hsv(values[0] / 360, values[1] / 100, values[2] / 100)
                else:
                    self.set(QColor(*values))
        except ValueError:
            pass
        self.refresh()

    def hsv(self, h, s, v):
        self.sv.h = self.hue.h = h
        self.sv.s, self.sv.v = s, v
        self.color = QColor.fromHsvF(h, s, v)
        self.refresh()
        self.changed.emit(self.color.getRgb()[:3])

    def set(self, c):
        h, s, v, _ = c.getHsvF()
        self.hsv(h if h >= 0 else self.sv.h, s, v)

    def refresh(self):
        self.hue.update()
        self.sv.update()
        self.chip.setStyleSheet("background:" + self.color.name())
        self.code.setText(self.color.name().upper())
        hsv = self.model.currentIndex()
        values = (
            [
                round(self.sv.h * 360) % 360,
                round(self.sv.s * 100),
                round(self.sv.v * 100),
            ]
            if hsv
            else self.color.getRgb()[:3]
        )
        for field, k, n in zip(self.fields, "HSV" if hsv else "RGB", values):
            field.setToolTip(k)
            field.setText(str(n))
