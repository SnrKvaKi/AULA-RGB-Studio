import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

ASSETS = Path(__file__).resolve().parents[1] / "assets"
ICONS = json.loads((ASSETS / "icons.json").read_text())


def icon(name, color="#bec6d1"):
    renderer = QSvgRenderer(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24"><path d="{ICONS[name]}" fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'.encode()
    )
    pix = QPixmap(48, 48)
    pix.fill(Qt.transparent)
    with QPainter(pix) as p:
        renderer.render(p)
    return QIcon(pix)


def theme(accent):
    ink = "#111b18" if QColor(accent).lightness() > 126 else "#ffffff"
    return """
QWidget {color:#eef2f6;font-size:14px;}
QMainWindow,QDialog,QMenu,QMessageBox,QInputDialog {background:#121417}
QFrame#panel,QFrame#rail,QListWidget,QScrollArea {background:#1b1e22;border:0;border-radius:12px}
QFrame#canvas {background:#181b1f;border:1px solid #272b30;border-radius:16px}
QFrame#rail {border-radius:0;background:#1b1e22}
QLabel#title {font-size:25px;font-weight:700}
QLabel#subtitle {font-size:17px;font-weight:600}
QLabel#muted {color:#acb5bf;font-size:13px}
QLabel#badge {background:#393023;color:#ffcb86;padding:6px 12px;border-radius:12px;font-weight:700;font-size:12px}
QPushButton,QLineEdit,QComboBox,QSpinBox,QListWidget::item,QMenu::item {border-radius:8px;background:#282c32;border:1px solid #363b41;padding:8px 11px;}
QPushButton {font-weight:600}
QPushButton#tool {background:transparent;border:none;padding:2px}
QPushButton:hover,QPushButton#tool:hover,QMenu::item:selected,QListWidget::item:hover {background:#353b43}
QPushButton:checked,QPushButton#tool:checked,QListWidget::item:selected {background:#2b3937;color:ACCENT;border:1px solid ACCENT}
QPushButton#primary {background:ACCENT;color:INK;border:none;padding:10px 12px}
QPushButton#primary:hover {border:1px solid white;padding:9px 11px}
QPushButton:disabled,QPushButton#primary:disabled {background:#282c32;color:#818991}
QSlider::groove:horizontal {height:5px;border-radius:2px;background:#363c43}
QSlider::sub-page:horizontal {background:ACCENT;border-radius:2px}
QSlider::handle:horizontal {background:#eff4fa;width:14px;margin:-5px 0;border-radius:7px}
QSlider {min-height:20px}
QLineEdit:focus,QComboBox:focus {border:1px solid ACCENT}
QComboBox QAbstractItemView {background:#282c32;selection-background-color:#444b56}
QCheckBox {spacing:9px;padding:4px 0}
QCheckBox::indicator {width:17px;height:17px;border-radius:4px;background:#30343b;border:1px solid #626b76}
QCheckBox::indicator:checked {background:ACCENT;border:3px solid #34463e;width:13px;height:13px}
QScrollBar:vertical {background:#1b1e22;width:8px}
QScrollBar::handle:vertical {background:#474d55;border-radius:4px;min-height:30px}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0}
QToolTip {color:#fff;background:#272b30;padding:5px;border:none}
""".replace("ACCENT", accent).replace("INK", ink)
