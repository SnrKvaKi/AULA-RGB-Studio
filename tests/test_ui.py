import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys

import pytest
from PIL import Image
from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from core.layout import KEYS, NAMES
from hardware.device import MockHID, Request, Worker
from presets.storage import Library
from ui.studio import Studio


@pytest.fixture
def window(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda _, exc, tb: errors.append(exc))
    win = Studio(Library(tmp_path / "studio.json"), True)
    win.resize(1140, 710)
    win.show()
    try:
        QTest.qWait(260)
        assert win.status["connection"] == "Mock HID"
        yield win
    finally:
        win.timer.stop()
        win.quit_studio()
        win.worker.join(2)
        if win.audio:
            win.audio.join(4)
        win.hide()
        win.deleteLater()
        app.processEvents()
        assert not errors


def test_drag(window):
    w = window
    board = w.board
    u, origin = board.geometry_units()

    def point(name):
        return (origin + QPointF(*KEYS[NAMES.index(name)].center) * u).toPoint()

    for i, k in enumerate(KEYS):
        assert board.hit(QPointF(*k.center)) == i
    QTest.mouseClick(board, Qt.LeftButton, pos=point("A"))
    QTest.mouseClick(board, Qt.LeftButton, Qt.ControlModifier, point("W"))
    assert w.editor.selection == {NAMES.index("A"), NAMES.index("W")}
    QTest.mousePress(board, Qt.LeftButton, pos=point("Q"))
    QTest.mouseRelease(board, Qt.LeftButton, pos=point("D"))
    assert {NAMES[i] for i in w.editor.selection} == set("QWEASD")
    before = w.editor.colors
    w.tools["brush"].click()
    QTest.mousePress(board, Qt.LeftButton, pos=point("A"))
    QTest.mouseRelease(board, Qt.LeftButton, pos=point("F"))
    assert all(w.editor.colors[NAMES.index(k)] == board.brush for k in "ASDF")
    w.tools["undo"].click()
    assert w.editor.colors == before


def test_pages(window, tmp_path):
    w = window
    path = tmp_path / "tile.png"
    Image.new("RGB", (815, 330), (128, 220, 17)).save(path)
    w.load_image(path)
    assert w.board.colors[0] == (128, 220, 17)
    w.transfer_image()
    assert w.editor.colors[50] == (128, 220, 17)
    for i in range(7):
        w.nav[i].click()
        QTest.qWait(180)
        assert w.page == i
        assert not w.grab().isNull()
    w.language(1)
    w.navigate(0)
    assert w.title.text() == "RGB editor"
    w.sim_connection()
    w.worker.join(1)
    assert not w.status
    w.sim_connection()
    QTest.qWait(250)
    assert w.status
    w.apply()
    QTest.qWait(350)
    assert "mock" in w.notice.text()


def test_responsive(window, tmp_path):
    from threading import Event

    release = Event()

    class Blocked(MockHID):
        def apply(self, r):
            release.wait(3)

    worker = Worker(Blocked, tmp_path)
    worker.start()
    try:
        session, _ = worker.events.get(timeout=1)[1]
        assert worker.submit(Request(1), session)
        ticks = []
        QTimer.singleShot(20, lambda: ticks.append(1))
        QTest.qWait(100)
        assert ticks
    finally:
        release.set()
        worker.stop()
        worker.join(2)


def test_profile_and_presets(window, monkeypatch):
    w = window
    w.navigate(4)
    w.process.setEditText("javaw.exe")
    w.rule_preset.setCurrentText("Minecraft")
    w.priority.setValue(25)
    w.add_rule()
    w.priority.setValue(70)
    w.add_rule()
    assert w.rules == [["javaw.exe", "Minecraft", 70]]
    w.auto.setChecked(True)
    w.poll_profile()
    w.switch.since -= 10
    w.poll_profile()
    assert w.profile_result.text().endswith("Minecraft")
    w.auto.setChecked(False)
    w.navigate(5)
    w.search.setText("Minecraft")
    w.manage("fav")
    monkeypatch.setattr(w, "ask_name", lambda *_: "Craft")
    w.manage("rename")
    assert w.rules[0][1] == "Craft" and "Craft" in w.favorites
    assert Library(w.lib.path).settings["rules"] == w.rules


def test_missing_keyboard(tmp_path, monkeypatch):
    import open_aula_f75_api as aula

    def missing():
        raise aula.AulaError("F75 not found")

    monkeypatch.setattr(aula, "connect", missing)
    app = QApplication.instance() or QApplication([])
    win = Studio(Library(tmp_path / "studio.json"), False)
    try:
        win.show()
        QTest.qWait(300)
        assert not win.status and not win.applybtn.isEnabled()
        assert "F75 not found" in win.notice.text()
        win.action("fill")
        assert len(set(win.editor.colors)) == 1
    finally:
        win.timer.stop()
        win.quit_studio()
        win.worker.join(1)
        win.hide()
        win.deleteLater()
        app.processEvents()
