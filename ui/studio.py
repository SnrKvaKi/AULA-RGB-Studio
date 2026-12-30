import sys
from time import monotonic

from PySide6.QtCore import QPropertyAnimation, QTimer
from PySide6.QtGui import QColor, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QGraphicsOpacityEffect,
    QInputDialog,
    QMainWindow,
    QMenu,
    QMessageBox,
    QStackedWidget,
    QSystemTrayIcon,
)

from core.editor import Editor
from core.layout import scale
from hardware.device import MockHID, RealHID, Request, Worker
from presets.storage import DEFAULT_PALETTE, ROOT, Library, rgb
from profiles.windows import Switch
from ui.keyboard import Keyboard
from ui.management import Management
from ui.media import Media, Spectrum
from ui.style import ASSETS, icon, theme
from ui.widgets import (
    Picker,
    add,
    box,
    button,
    choose,
    combo,
    control,
    label,
    row,
    scroll,
    tool,
)


class Studio(Media, Management, QMainWindow):
    def __init__(self, library=None, demo=None):
        super().__init__()
        self.lib = library or Library()
        self.cfg = self.lib.settings
        self.en = self.cfg.get("lang") == "en"
        self.accent = self.cfg.get("accent", "#88dbb2")
        self.palette = self.cfg.setdefault("palette", DEFAULT_PALETTE.copy())
        self.rules = self.cfg.setdefault("rules", [])
        self.favorites = self.cfg.setdefault("favorites", [])
        self.current = self.cfg.get("last", "Lagoon")
        if self.current not in self.lib.items:
            self.current = next(iter(self.lib.items))
        self.editor = Editor(self.lib.items[self.current])
        self.demo = self.cfg.get("demo", sys.platform != "win32") if demo is None else demo
        self.worker = self.audio = self.tray = self.status = self.image = None
        self.session = 0
        self.switch = Switch()
        self.closing = False
        self.page = 0
        self.navigating = False
        self.debounce = QTimer(self)
        self.debounce.setSingleShot(True)
        self.debounce.timeout.connect(self.flush_changes)
        self.last_tick = 0
        self.setWindowIcon(QIcon(str(ASSETS / "studio.svg")))
        self.setWindowTitle("AULA RGB Studio")
        self.resize(1440, 900)
        self.setMinimumSize(1080, 685)
        self.build()
        self.bind()
        self.connect_device()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(150)
        if self.lib.warning:
            self.warn(
                self.t(
                    "Повреждён файл настроек. Сохранена исходная копия.|Invalid settings file. Original preserved."
                )
                + " "
                + self.lib.warning
            )

    def t(self, text):
        return text.split("|")[-1 if self.en else 0]

    def warn(self, text):
        QMessageBox.warning(self, "AULA RGB Studio", str(text))

    def confirm(self, text):
        return (
            QMessageBox.question(
                self,
                "AULA RGB Studio",
                text,
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            == QMessageBox.Yes
        )

    def save(self):
        self.cfg["last"] = self.current
        try:
            self.lib.save()
        except OSError as exc:
            self.warn(exc)

    def build(self):
        t = self.t
        self.setStyleSheet(theme(self.accent))
        names = [
            t(s)
            for s in [
                "Редактор RGB|RGB editor",
                "Изображения|Images",
                "Эффекты|Effects",
                "Цветомузыка|Audio visualizer",
                "Профили приложений|App profiles",
                "Библиотека пресетов|Preset library",
                "Настройки|Settings",
            ]
        ]
        self.titles = names
        root = box(gap=0)
        self.setCentralWidget(root)
        header = box(True, 14, 14, "rail")
        logo = label("")
        logo.setPixmap(self.windowIcon().pixmap(40, 40))
        brand = label("AULA  RGB Studio", "subtitle")
        brand.setMinimumWidth(163)
        self.connection = label("AULA F75")
        self.badge = label("", "badge")
        self.savebtn = button(t("Сохранить пресет|Save preset"), self.save_as, symbol="save")
        self.applybtn = button(t("Применить|Apply"), self.apply, "primary")
        self.applybtn.setMinimumWidth(122)
        self.sync = QCheckBox(t("Автоприменение|Auto apply"))
        self.sync.toggled.connect(self.sync_changed)
        add(
            header,
            logo,
            brand,
            self.connection,
            self.badge,
            None,
            self.sync,
            self.savebtn,
            self.applybtn,
        )
        rail = box(False, 13, 16, "rail")
        self.nav = []
        for i, k in enumerate("pen pic fx audio app lib set".split()):
            if i == 6:
                add(rail, None)
            b = tool(k, names[i], lambda i=i: self.navigate(i), 48)
            b.setCheckable(True)
            self.nav.append(b)
            add(rail, b)
        self.pages = QStackedWidget()
        self.stack = QStackedWidget()
        main = box(False, 25, 18)
        self.title = label(names[0], "title")
        self.sub = label("", "muted")
        self.view = button(t("Свечение|Glow"), lambda: self.set_view(False))
        self.flat = button(t("Схема|Map"), lambda: self.set_view(True))
        for b in [self.view, self.flat]:
            b.setCheckable(True)
        add(main, row(self.title, self.sub, None, self.view, self.flat))
        canvas = box(False, 13, 8, "canvas")
        self.toolbar = box(True, gap=5)
        self.tools = {}
        for name, sym, tip in [
            ("select", "sel", "Выделить|Select"),
            ("brush", "brush", "Кисть|Brush"),
            ("pick", "drop", "Пипетка|Eyedropper"),
            ("fill", "fill", "Залить всё|Fill all"),
            ("gradient", "grad", "Градиент|Gradient"),
            ("erase", "erase", "Ластик|Erase"),
            ("undo", "undo", "Отменить|Undo"),
            ("redo", "redo", "Повторить|Redo"),
            ("copy", "copy", "Копировать|Copy"),
        ]:
            b = tool(sym, t(tip), lambda n=name: self.action(n), 36)
            b.setCheckable(name in ("select", "brush", "pick", "erase"))
            self.tools[name] = b
            add(self.toolbar, b)
        self.count = label("", "muted")
        add(self.toolbar, None, self.count)
        self.board = Keyboard(self.editor)
        self.board.changed.connect(self.refresh)
        self.board.picked.connect(self.picked)
        self.board.dropped.connect(self.load_image)
        self.board.moved.connect(self.move_image)
        self.board.zoomed.connect(self.zoom_image)
        self.caption = label("", "muted", True)
        self.summary = label("")
        add(canvas, self.toolbar, (self.board, 1), row((self.caption, 1), self.summary))
        add(main, (canvas, 1))
        self.recent = box(gap=8)
        self.recentButtons = []
        add(
            self.recent,
            row(
                label(t("Недавние пресеты|Recent presets"), "subtitle"),
                None,
                button(t("Все пресеты  →|All presets  →"), lambda: self.navigate(5), "tool"),
            ),
        )
        cards = row()
        for i in range(5):
            card = button("", lambda i=i: self.load_preset(self.recent_names[i]))
            card.setCheckable(True)
            card.setMinimumWidth(0)
            from PySide6.QtWidgets import QSizePolicy

            card.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            card.setFixedHeight(110)
            self.recentButtons.append(card)
            add(cards, (card, 1))
        add(self.recent, cards)
        self.spectrum = Spectrum()
        add(main, self.recent, self.spectrum)
        self.stack.setFixedWidth(318)
        for build in (
            self.editor_panel,
            self.image_panel,
            self.effects_panel,
            self.audio_panel,
        ):
            self.stack.addWidget(scroll(build()))
        self.pages.addWidget(row((main, 1), self.stack, gap=0))
        for build in (self.profiles_page, self.library_page, self.settings_page):
            self.pages.addWidget(build())
        self.notice = label("", "muted")
        self.notice.setContentsMargins(15, 4, 10, 5)
        body = box(gap=0)
        add(body, (self.pages, 1), self.notice)
        add(root, header, (row(rail, (body, 1), gap=0), 1))
        self.setup_tray()
        self.library_changed()
        self.set_view(self.cfg.get("flat", False))
        self.action("select")
        self.navigate(0)

    def bind(self):
        for key, name in [
            ("Ctrl+Z", "undo"),
            ("Ctrl+Shift+Z", "redo"),
            ("Ctrl+Y", "redo"),
            ("Ctrl+C", "copy"),
            ("Ctrl+V", "paste"),
            ("Delete", "clear"),
            ("Ctrl+A", "all"),
            ("Ctrl+S", "save"),
        ]:
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(lambda n=name: self.action(n) if self.page == 0 else None)

    def set_view(self, flat):
        self.cfg["flat"] = self.board.flat = flat
        self.view.setChecked(not flat)
        self.flat.setChecked(flat)
        self.board.update()

    def navigate(self, page):
        self.debounce.stop()
        self.navigating = True
        self.page = page
        if page != 3:
            self.stop_audio()
        self.pages.setCurrentIndex(max(0, page - 3))
        for i, b in enumerate(self.nav):
            b.setChecked(i == page)
            b.setIcon(
                icon(
                    "pen pic fx audio app lib set".split()[i],
                    self.accent if i == page else "#abb3bf",
                )
            )
        self.savebtn.setVisible(page in (0, 1))
        self.sync.setVisible(page in (0, 1, 2))
        self.applybtn.setVisible(page in (0, 1) and not self.sync.isChecked())
        if page == 2:
            self.effect_view()
        self.toolbar.setVisible(page == 0)
        self.sub.setVisible(page == 0)
        self.recent.setVisible(page == 0)
        self.spectrum.setVisible(page == 3)
        self.board.overlay = None
        self.title.setText(self.titles[page])
        self.board.mode = ["select", "image", "preview", "preview"][min(page, 3)]
        if page < 4:
            self.stack.setCurrentIndex(page)
        if page == 0:
            self.action("select")
        if page == 1:
            self.render_image()
        if page == 3:
            self.list_audio()
        if page == 4:
            self.refresh_processes()
        self.refresh()
        self.update_status()
        self.navigating = False
        fade = QGraphicsOpacityEffect(self.pages)
        self.pages.setGraphicsEffect(fade)
        self.anim = QPropertyAnimation(fade, b"opacity", self)
        self.anim.setDuration(150)
        self.anim.setStartValue(0.68)
        self.anim.setEndValue(1.0)
        self.anim.finished.connect(lambda: fade.setEnabled(False))
        self.anim.start(QPropertyAnimation.DeleteWhenStopped)

    def editor_panel(self):
        t = self.t
        p = box(False, 20, 13)
        self.sampling = False
        self.picker = Picker()
        self.picker.changed.connect(self.brush_changed)
        add(
            p,
            row(
                label(t("Цвет клавиш|Key color"), "subtitle"),
                None,
                tool("drop", t("Пипетка|Pick color"), lambda: self.action("pick")),
            ),
            self.picker,
        )
        self.brightness = control(p, t("Яркость|Brightness"), 100, action=lambda _: self.refresh())
        self.named = self.cfg.setdefault("palettes", {})
        self.swatches = row(gap=5)
        self.render_palette()
        self.gradient_axis = combo(
            [
                t("Горизонтальный|Horizontal"),
                t("Вертикальный|Vertical"),
                t("Радиальный|Radial"),
            ]
        )
        self.end_color = button("", self.choose_end)
        self.end_color.setFixedWidth(38)
        self.set_end("#8075ff")
        add(
            p,
            row(
                label(t("Моя палитра|My palette"), "subtitle"),
                None,
                tool("save", t("Сохранить палитру|Save palette"), self.save_palette, 32),
                tool("lib", t("Загрузить палитру|Load palette"), self.load_palette, 32),
                tool("plus", t("Добавить текущий цвет|Add current color"), self.add_color, 32),
            ),
            self.swatches,
            row(label(t("Градиент|Gradient")), None),
            row(
                self.gradient_axis,
                self.end_color,
                tool(
                    "grad",
                    t("Создать градиент|Apply gradient"),
                    lambda: self.action("gradient"),
                ),
            ),
            button(t("Погасить остальные|Turn off other keys"), lambda: self.action("isolate")),
            None,
            button(
                t("Окрасить выделение|Paint selection"),
                lambda: self.action("paint"),
                "primary",
            ),
            row(
                button(t("Очистить|Clear"), lambda: self.action("clear")),
                button(t("Вставить|Paste"), lambda: self.action("paste")),
            ),
        )
        return p

    def save_palette(self):
        title = self.t("Сохранить палитру|Save palette")
        name, ok = QInputDialog.getText(self, title, self.t("Имя|Name"))
        name = name.strip()
        if not ok:
            return
        if not name or len(name) > 64 or not name.isprintable():
            self.warn(self.t("Укажите от 1 до 64 символов.|Enter 1 to 64 characters."))
            return
        if name in self.named and not self.confirm(self.t("Заменить палитру?|Replace palette?")):
            return
        self.named[name] = self.palette.copy()
        self.save()

    def load_palette(self):
        menu = QMenu(self)
        menu.addAction(self.t("Стандартная|Default"), lambda: self.use_palette(DEFAULT_PALETTE))
        for name, colors in self.named.items():
            menu.addAction(name, lambda checked=False, c=colors: self.use_palette(c))
        from PySide6.QtGui import QCursor

        menu.exec(QCursor.pos())
        menu.deleteLater()

    def use_palette(self, colors):
        self.palette[:] = colors
        self.render_palette()
        self.picker.set(QColor(colors[0]))
        for buttons in (self.audio_colors, self.fx_colors):
            for b, c in zip(buttons, colors):
                b.value = c
                b.setStyleSheet("background:" + c)
        self.save()

    def render_palette(self):
        layout = self.swatches.layout()
        while layout.count():
            layout.takeAt(0).widget().deleteLater()
        for color in self.palette:
            b = button("", lambda c=color: self.picker.set(QColor(c)))
            b.setFixedSize(31, 31)
            b.setStyleSheet("background:" + color + ";border-radius:15px;border:none;")
            b.setToolTip(color)
            add(self.swatches, b)

    def add_color(self):
        c = self.picker.color.name()
        self.palette[:] = [c] + [s for s in self.palette if s != c][:6]
        self.render_palette()
        self.save()

    def set_end(self, c):
        self.end = c
        self.end_color.setStyleSheet("background:" + c)
        self.end_color.setToolTip(self.t("Конечный цвет|End color"))

    def choose_end(self):
        self.set_end(choose(self, self.end))

    def picked(self, color):
        if self.page == 0:
            self.sampling = True
            self.picker.set(QColor(*color))
            self.sampling = False
            self.action("brush")

    def action(self, name):
        ed = self.editor
        if name in ("select", "brush", "pick", "erase"):
            self.board.mode = name
            for key, b in self.tools.items():
                b.setChecked(key == name)
        elif name == "fill":
            ed.paint(range(80), [self.board.brush])
        elif name == "gradient":
            ed.gradient([self.board.brush, rgb(self.end)], self.gradient_axis.currentIndex())
        elif name == "isolate":
            if ed.selection:
                ed.paint(set(range(80)) - ed.selection, [(0, 0, 0)])
            else:
                self.notice.setText(
                    self.t(
                        "Сначала выделите клавиши, которые хотите оставить.|Select the keys to keep first."
                    )
                )
        elif name == "clear":
            ed.paint(ed.selection, [(0, 0, 0)])
        elif name == "paint":
            ed.paint(ed.selection, [self.board.brush])
        elif name == "copy":
            ed.copy()
        elif name == "paste":
            ed.paste()
        elif name == "all":
            ed.selection = set(range(80))
        elif name == "save":
            self.save_as()
        elif name in ("undo", "redo"):
            ed.history(name == "redo")
        self.refresh()

    def brush_changed(self, color):
        self.board.brush = color
        if self.board.mode == "select" and self.editor.selection and not self.sampling:
            self.action("paint")

    def sync_changed(self, on):
        if self.status and self.status["connection"] == "USB":
            self.cfg["live_usb"] = on
            self.save()
        if not on and self.worker and self.sync.isEnabled():
            self.worker.cancel_edits()
        self.debounce.stop()
        self.applybtn.setVisible(not on and self.page in (0, 1))
        self.hw_apply.setVisible(not on)
        if on:
            self.schedule()

    def schedule(self):
        if self.sync.isChecked() and self.status and not self.navigating and self.page in (0, 1, 2):
            if self.page == 2 and self.destination.currentIndex():
                return
            self.debounce.start(100)

    def flush_changes(self):
        if self.closing or not self.status or not self.sync.isChecked():
            return
        if QApplication.mouseButtons() or QApplication.activeModalWidget():
            self.debounce.start(50)
            return
        if self.page == 2 and not self.destination.currentIndex():
            self.apply_native()
        elif self.page == 0 or (self.page == 1 and self.image is not None):
            self.apply()

    def refresh(self):
        if self.page == 0:
            previous = self.board.colors
            self.board.colors = scale(self.editor.colors, self.brightness.value())
            if previous != self.board.colors:
                self.schedule()
            self.sub.setText(
                "/   "
                + self.current[:20]
                + ("  •" if self.board.colors != self.lib.items[self.current] else "")
            )
            total = len(self.editor.selection)
            self.count.setText(self.t("Выбрано |Selected ") + f"{total} / 80")
            self.caption.setText(
                self.t(
                    "Ctrl + клик для выбора нескольких клавиш  ·  ПКМ для пипетки|Ctrl + click for multiple keys  ·  Right click to sample"
                )
            )
        elif self.page == 2 and not self.destination.currentIndex():
            self.caption.setText(
                self.t(
                    "Схема цвета. Анимацию воспроизводит сама клавиатура.|Color sample. The keyboard runs the animation."
                )
            )
        elif self.page == 1:
            self.caption.setText(
                self.t(
                    "Перетащите файл сюда. Колесо меняет масштаб.|Drop an image here. Scroll to zoom."
                )
            )
        else:
            self.caption.setText(
                self.t(
                    "Только предпросмотр. Частые записи через HID прерывают ввод.|Preview only. Frequent HID writes interrupt typing."
                )
            )
        self.board.update()

    def connect_device(self):
        self.status = None
        self.session = 0
        self.worker = Worker(
            MockHID if self.demo else RealHID,
            ROOT / "backups",
            0.15 if self.demo else 1.3,
        )
        self.worker.start()
        self.update_status()

    def update_status(self):
        t = self.t
        info = self.status or {}
        online = bool(info)
        self.badge.setText(
            t("ДЕМО|DEMO")
            if self.demo
            else t("Подключено|Connected")
            if online
            else t("Нет связи|Offline")
        )
        battery = info.get("battery")
        charge = (
            f"   {battery} %" if battery is not None and info.get("connection") != "USB" else ""
        )
        self.connection.setText(
            "AULA F75  ·  " + info.get("connection", t("Отключена|Disconnected")) + charge
        )
        self.applybtn.setEnabled(online and (self.page == 0 or self.image is not None))
        self.hw_apply.setEnabled(online)
        allowed = online and (self.demo or info.get("connection") == "USB")
        if not allowed or not self.sync.isEnabled():
            # Restore the preference without applying a stale canvas on connection.
            live = allowed and (self.demo or self.cfg.get("live_usb", True))
            self.sync.blockSignals(True)
            self.sync.setChecked(live)
            self.sync.blockSignals(False)
            self.debounce.stop()
            self.applybtn.setVisible(not live and self.page in (0, 1))
            self.hw_apply.setVisible(not live)
        self.sync.setEnabled(allowed)
        self.sync.setToolTip(
            t(
                "USB и демо. Запись после отпускания кнопки мыши может прервать ввод.|USB and demo. Writes on mouse release may interrupt typing."
            )
        )
        self.simulate.setEnabled(self.demo)
        self.simulate.setText(
            t("Отключить макет|Disconnect mock") if online else t("Подключить макет|Connect mock")
        )

    def send(self, req, automatic=False):
        if not self.status:
            return
        session = self.session
        consent = False
        if not self.worker.authorized and not self.worker.consent:
            if automatic:
                return
            consent = self.confirm(
                self.t(
                    "Сохранить исходные настройки и цвета в локальную копию и применить подсветку? Ввод может прерваться примерно на секунду при каждой записи. Bluetooth может занять несколько минут.|Back up current settings and colors locally and apply lighting? Each write may interrupt typing for about one second. Bluetooth can take minutes."
                )
            )
            if not consent:
                self.sync.setChecked(False)
                return
        if not automatic:
            self.debounce.stop()
        if self.worker.submit(req, session, consent, automatic):
            self.notice.setText(self.t("В очереди…|Queued…"))

    def apply(self):
        if self.page == 1:
            self.render_image()
        if self.page in (0, 1):
            self.send(Request(277, self.board.colors))

    def tick(self):
        t = self.t
        if self.closing:
            if not self.worker.is_alive() and not (self.audio and self.audio.is_alive()):
                self.timer.stop()
                QApplication.exit(0)
            return
        while not self.worker.events.empty():
            kind, data = self.worker.events.get()
            if kind == "online":
                self.session, self.status = data
                self.notice.setText(
                    t(
                        "Деморежим. Изменения остаются на компьютере.|Demo mode. Changes stay on this computer."
                    )
                    if self.demo
                    else t("Готово к настройке подсветки.|Ready to edit lighting.")
                )
                self.switch = Switch()
                if not self.demo and self.status["connection"] == "Bluetooth":
                    self.auto.setChecked(False)
            elif kind == "failed":
                self.notice.setText(
                    t("USB на связи. Запись не подтверждена. |USB online. Write not confirmed. ")
                    + data[:80]
                )
            elif kind == "status":
                self.status = data
            elif kind == "offline":
                self.status = None
                self.notice.setText(
                    t(
                        "Проверьте кабель или приёмник и закройте AULA в трее. Повторный поиск…  |Check cable or receiver and quit AULA in the tray. Retrying…  "
                    )
                    + data[:65]
                )
            else:
                messages = dict(
                    backup="Резервное копирование…|Backing up…",
                    saved="Копия сохранена|Backup saved",
                    writing="Применение…|Applying…",
                    simulated="ДЕМО • Изменения применены к макету|DEMO • Applied to mock device",
                    applied="Запись подтверждена клавиатурой|Keyboard confirmed write",
                    unchanged="Без изменений|Unchanged",
                )
                self.notice.setText(t(messages[kind]))
            self.update_status()
        now = monotonic()
        if now - self.last_tick > 0.5:
            self.last_tick = now
            self.poll_profile()
        self.media_tick(now)
        interval = (
            35 if self.page in (2, 3) and self.isVisible() and not self.isMinimized() else 200
        )
        if self.timer.interval() != interval:
            self.timer.setInterval(interval)

    def closeEvent(self, event):
        if self.closing:
            event.accept()
            return
        event.ignore()
        if self.tray and self.cfg.get("to_tray", True):
            self.stop_audio()
            self.hide()
        else:
            self.quit_studio()

    def quit_studio(self):
        if self.closing:
            return
        self.closing = True
        self.save()
        if self.tray:
            self.tray.hide()
        self.stop_audio()
        self.worker.stop()
        self.notice.setText(self.t("Завершение активной операции…|Finishing current operation…"))
        self.centralWidget().setEnabled(False)

    def setup_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        if self.tray:
            self.tray.hide()
            self.tray.deleteLater()
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.menu = QMenu(self)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(
            lambda r: self.restore() if r == QSystemTrayIcon.Trigger else None
        )
        self.tray.show()

    def restore(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def tray_menu(self):
        if not self.tray:
            return
        self.menu.clear()
        self.menu.addAction("AULA RGB Studio", self.restore)
        sub = self.menu.addMenu(self.t("Пресеты|Presets"))
        for name in self.lib.items:
            sub.addAction(name, lambda checked=False, n=name: self.quick(n))
        self.menu.addAction(
            self.t("Отключить автопрофили|Disable auto profiles"),
            lambda: self.auto.setChecked(False),
        )
        self.menu.addAction(self.t("Выход|Quit"), self.quit_studio)

    def quick(self, name):
        self.load_preset(name)
        if not self.worker.authorized:
            self.restore()
        self.apply()
