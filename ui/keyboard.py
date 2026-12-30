from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QSizePolicy, QWidget

from core.layout import BLACK, HEIGHT, KEYS, WIDTH


def rect(k):
    return QRectF(k.x + 0.04, k.y + 0.04, k.width - 0.08, 0.92)


def draw(p, colors, unit, flat=False, mini=False, selected=(), hover=None):
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(unit, unit)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#393f46"))
    p.drawRoundedRect(QRectF(-0.26, -0.26, WIDTH + 0.52, HEIGHT + 0.52), 0.4, 0.4)
    p.setBrush(QColor("#101216"))
    p.drawRoundedRect(QRectF(-0.07, -0.07, WIDTH + 0.14, HEIGHT + 0.14), 0.2, 0.2)
    if not flat and not mini:
        for i, k in enumerate(KEYS):
            glow = QColor(*colors[i])
            for w, a in ((0.33, 26), (0.17, 45), (0.09, 90)):
                glow.setAlpha(a)
                p.setPen(QPen(glow, w))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(rect(k), 0.16, 0.16)
    for i, k in enumerate(KEYS):
        r = rect(k)
        col = QColor(*colors[i])
        if mini:
            p.setBrush(col)
            p.drawRoundedRect(r, 0.09, 0.09)
            continue
        if not flat:
            p.setPen(QPen(col, 0.018))
            p.setBrush(QColor("#151820"))
            p.drawRoundedRect(r, 0.14, 0.14)
            cap = QLinearGradient(r.topLeft(), r.bottomLeft())
            cap.setColorAt(0, QColor("#383f46"))
            cap.setColorAt(1, QColor("#21262c"))
            p.setBrush(cap)
            p.setPen(QPen(QColor("#525960"), 0.014))
            p.drawRoundedRect(r.adjusted(0.035, 0.02, -0.035, -0.09), 0.12, 0.12)
        else:
            p.setBrush(col)
            p.setPen(QPen(QColor("#454b55"), 0.012))
            p.drawRoundedRect(r, 0.13, 0.13)
        if i in selected or hover == i:
            p.setBrush(QColor(255, 255, 255, 42))
            p.setPen(QPen(QColor("#ffffff"), 0.048 if i in selected else 0.02))
            p.drawRoundedRect(r, 0.13, 0.13)
        # Work in pixels for font hinting, including fractional Windows scaling.
        p.save()
        p.scale(1 / unit, 1 / unit)
        font = QFont(p.font())
        font.setPixelSize(max(8, int(unit * (0.235 if len(k.label) > 2 else 0.28))))
        font.setWeight(QFont.DemiBold)
        p.setFont(font)
        ink = (
            QColor("#e4e9f1")
            if flat and col.lightness() < 125
            else QColor("#16181b")
            if flat
            else col
            if col.lightness() > 90
            else QColor("#a2acbf")
        )
        p.setPen(ink)
        x, y = k.center
        p.drawText(
            QRectF(k.x * unit, (k.y - 0.035) * unit, k.width * unit, unit),
            Qt.AlignCenter,
            k.label,
        )
        p.restore()
    p.setPen(Qt.NoPen)
    for radius, c in [
        (0.51, "#090a0d"),
        (0.45, "#676c72"),
        (0.41, "#34393f"),
        (0.34, "#262a30"),
    ]:
        p.setBrush(QColor(c))
        p.drawEllipse(QPointF(15.8, 0.5), radius, radius)
    p.setPen(QPen(QColor("#eeeeee"), 0.04))
    p.drawLine(QPointF(15.8, 0.12), QPointF(15.8, 0.27))


def thumbnail(colors, width=164):
    u = width / (WIDTH + 0.6)
    pm = QPixmap(width, round(u * (HEIGHT + 0.6)))
    pm.fill(Qt.transparent)
    with QPainter(pm) as p:
        p.translate(u * 0.3, u * 0.3)
        draw(p, colors, u, mini=True)
    return pm


class Keyboard(QWidget):
    changed = Signal()
    picked = Signal(tuple)
    moved = Signal(float, float)
    zoomed = Signal(float)
    dropped = Signal(str)

    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.colors = BLACK
        self.flat = False
        self.mode = "select"
        self.brush = (101, 239, 173)
        self.start = self.hover = self.rubber = self.overlay = None
        self.opacity = 0.5
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setMinimumSize(425, 190)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def geometry_units(self):
        u = min(self.width() / (WIDTH + 0.72), self.height() / (HEIGHT + 0.72))
        return u, QPointF((self.width() - WIDTH * u) / 2, (self.height() - HEIGHT * u) / 2)

    def paintEvent(self, event):
        u, origin = self.geometry_units()
        with QPainter(self) as p:
            p.translate(origin)
            draw(
                p,
                self.colors,
                u,
                self.flat,
                selected=self.editor.selection if self.mode not in ("image", "preview") else (),
                hover=self.hover,
            )
            if self.overlay is not None:
                p.setOpacity(self.opacity)
                p.drawImage(QRectF(0, 0, WIDTH, HEIGHT), self.overlay)
            if self.rubber is not None:
                p.setBrush(QColor(150, 210, 220, 50))
                p.setPen(QPen(QColor("white"), 0.02, Qt.DashLine))
                p.drawRect(self.rubber)

    def point(self, e):
        u, origin = self.geometry_units()
        return (e.position() - origin) / u

    def hit(self, pt):
        return next((i for i, k in enumerate(KEYS) if rect(k).contains(pt)), None)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and e.mimeData().urls()[0].isLocalFile():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.dropped.emit(e.mimeData().urls()[0].toLocalFile())
        e.acceptProposedAction()

    def wheelEvent(self, e):
        if self.mode == "image":
            self.zoomed.emit(1.12 ** (e.angleDelta().y() / 120))

    def mousePressEvent(self, e):
        if self.mode == "preview":
            return
        pos = self.point(e)
        k = self.hit(pos)
        if self.mode == "pick" or e.button() == Qt.RightButton:
            if k is not None:
                self.picked.emit(self.editor.colors[k])
            return
        self.start = self.last = pos
        self.before = self.editor.colors
        self.base = (
            self.editor.selection.copy()
            if e.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier)
            else set()
        )
        if self.mode == "select":
            self.editor.selection = self.base ^ ({k} if k is not None else set())
            self.changed.emit()
        elif self.mode != "image":
            self.stroke(pos)

    def stroke(self, pos):
        steps = int((pos - self.last).manhattanLength() * 4) + 1
        hits = {self.hit(self.last + (pos - self.last) * (i / steps)) for i in range(1, steps + 1)}
        hits.discard(None)
        self.editor.paint(hits, [self.brush if self.mode == "brush" else (0, 0, 0)], False)
        self.changed.emit()

    def mouseMoveEvent(self, e):
        pos = self.point(e)
        self.hover = self.hit(pos)
        self.update()
        if self.start is None:
            return
        if self.mode == "image":
            delta = pos - self.last
            self.moved.emit(delta.x(), delta.y())
        elif self.mode == "select":
            if (pos - self.start).manhattanLength() > 0.14:
                self.rubber = QRectF(self.start, pos).normalized()
                self.editor.selection = self.base | {
                    i for i, k in enumerate(KEYS) if rect(k).intersects(self.rubber)
                }
                self.changed.emit()
        elif self.mode in ("erase", "brush"):
            self.stroke(pos)
        self.last = pos

    def leaveEvent(self, e):
        self.hover = None
        self.update()

    def mouseReleaseEvent(self, e):
        if self.start is not None:
            self.mouseMoveEvent(e)
            self.editor.commit(self.before)
            self.start = self.rubber = None
            self.update()
