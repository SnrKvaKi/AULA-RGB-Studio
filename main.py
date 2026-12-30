import sys

from PySide6.QtCore import QLockFile, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from presets.storage import ROOT
from ui.studio import Studio


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("AULA RGB Studio")
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI" if sys.platform == "win32" else "Noto Sans", 10))
    app.setQuitOnLastWindowClosed(False)
    ROOT.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(ROOT / "studio.lock"))
    if not lock.tryLock(0):
        return 2
    smoke_test = "--smoke" in sys.argv
    win = Studio(demo=True if "--demo" in sys.argv or smoke_test else None)
    if "--tray" not in sys.argv or not win.tray:
        win.show()
    if smoke_test:

        def smoke():
            if win.demo and win.status and len(win.board.colors) == 80:
                win.grab().save("studio-smoke.png")
            win.quit_studio()

        QTimer.singleShot(850, smoke)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
