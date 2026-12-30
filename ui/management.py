import sys

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QInputDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QSizePolicy,
    QSpinBox,
)

from hardware.device import Request
from presets import storage
from profiles import windows
from ui.keyboard import thumbnail
from ui.style import theme
from ui.widgets import add, box, button, choose, combo, label, row


class Management:
    def library_page(self):
        t = self.t
        page = box(False, 30, 18)
        self.search = QLineEdit()
        self.search.setPlaceholderText(t("Найти пресет…|Search presets…"))
        self.search.textChanged.connect(self.filter_items)
        self.only_fav = QCheckBox(t("Избранное|Favorites"))
        self.only_fav.toggled.connect(self.filter_items)
        self.listing = QListWidget()
        self.listing.setIconSize(QSize(130, 56))
        self.listing.setSpacing(4)
        self.listing.itemDoubleClicked.connect(lambda _: self.manage("edit"))
        add(
            page,
            row(
                label(t("Библиотека пресетов|Preset library"), "title"),
                None,
                button(t("Импорт JSON|Import JSON"), self.import_file),
                button(t("Создать|New preset"), self.new_preset, "primary", "plus"),
            ),
            row((self.search, 1), self.only_fav),
            (self.listing, 1),
        )
        actions = row()
        for key, text in [
            ("edit", "Редактировать|Edit"),
            ("fav", "★"),
            ("rename", "Переименовать|Rename"),
            ("copy", "Дублировать|Duplicate"),
            ("export", "Экспорт JSON|Export JSON"),
            ("delete", "Удалить|Delete"),
        ]:
            add(actions, button(t(text), lambda k=key: self.manage(k)))
        add(page, actions)
        return page

    def new_preset(self):
        name = self.ask_name("")
        if name:
            from core.layout import BLACK

            self.lib.items[name] = BLACK
            self.load_preset(name)

    def filter_items(self, *_):
        self.listing.clear()
        for name, colors in self.lib.items.items():
            favorite = name in self.favorites
            if self.search.text().casefold() not in name.casefold() or (
                self.only_fav.isChecked() and not favorite
            ):
                continue
            item = QListWidgetItem(QIcon(thumbnail(colors)), ("★    " if favorite else "") + name)
            item.setData(Qt.UserRole, name)
            self.listing.addItem(item)
            if name == self.current:
                self.listing.setCurrentItem(item)
        if not self.listing.currentItem() and self.listing.count():
            self.listing.setCurrentRow(0)

    def library_changed(self):
        self.filter_items()
        self.tray_menu()
        self.recent_names = list(
            dict.fromkeys(
                [self.current]
                + [k for k in self.cfg.get("recent", []) if k in self.lib.items]
                + list(self.lib.items)
            )
        )[:5]
        for i, b in enumerate(self.recentButtons):
            b.setVisible(i < len(self.recent_names))
            if i >= len(self.recent_names):
                continue
            name = self.recent_names[i]
            b.setChecked(i == 0)
            b.setToolTip(name)
            if b.layout() is None:
                from PySide6.QtWidgets import QVBoxLayout

                layout = QVBoxLayout(b)
                layout.setContentsMargins(6, 5, 6, 5)
                for _ in range(2):
                    w = label("")
                    w.setAttribute(Qt.WA_TransparentForMouseEvents)
                    w.setAlignment(Qt.AlignCenter)
                    w.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
                    layout.addWidget(w)
            b.layout().itemAt(0).widget().setPixmap(thumbnail(self.lib.items[name], 120))
            b.layout().itemAt(1).widget().setText(name[:15])
        self.cfg["recent"] = self.recent_names
        for w in [self.rule_preset, self.default]:
            value = (
                w.currentText() if w == self.rule_preset else self.cfg.get("default", self.current)
            )
            w.blockSignals(True)
            w.clear()
            w.addItems(list(self.lib.items))
            w.setCurrentText(value)
            w.blockSignals(False)
        self.cfg["default"] = self.default.currentText()
        self.refresh_rules()

    def load_preset(self, name):
        self.current = name
        self.editor.change(self.lib.items[name])
        self.editor.selection.clear()
        self.brightness.setValue(100)
        self.navigate(0)
        self.schedule()
        self.library_changed()
        self.save()

    def ask_name(self, start, replace=False):
        t = self.t
        name, ok = QInputDialog.getText(self, t("Пресет|Preset"), t("Название|Name"), text=start)
        if not ok:
            return
        name = name.strip()
        if not storage.valid_name(name):
            self.warn(t("Укажите от 1 до 64 символов.|Enter 1 to 64 characters."))
            return
        if name in self.lib.items:
            if not replace:
                self.warn(t("Такое имя уже существует.|Name already exists."))
                return
            if not self.confirm(t("Заменить пресет |Replace preset ") + name + "?"):
                return
        return name

    def save_as(self):
        if self.page == 1:
            if self.image is None:
                return
            self.render_image()
        name = self.ask_name(self.current if self.page == 0 else "", True)
        if name:
            self.lib.items[name] = self.board.colors
            if self.page == 0:
                self.load_preset(name)
            else:
                self.cfg["recent"] = [name] + self.recent_names
                self.library_changed()
                self.save()

    def import_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "JSON", "", "JSON (*.json)")
        if not path:
            return
        try:
            name, colors = storage.parse(storage.read(path))
        except (ValueError, OSError, RecursionError) as exc:
            self.warn(self.t("Ошибка импорта. |Import error. ") + str(exc))
            return
        if name in self.lib.items:
            name = self.ask_name(name[:56] + " (2)", True)
        if name:
            self.lib.items[name] = colors
            self.load_preset(name)

    def manage(self, key):
        item = self.listing.currentItem()
        if not item:
            return
        name = item.data(Qt.UserRole)
        colors = self.lib.items[name]
        if key == "edit":
            return self.load_preset(name)
        if key == "export":
            path, _ = QFileDialog.getSaveFileName(self, "JSON", "F75.json", "JSON (*.json)")
            if path:
                try:
                    storage.write(path, storage.document(name, colors))
                except OSError as exc:
                    self.warn(exc)
            return
        if key == "fav":
            if name in self.favorites:
                self.favorites.remove(name)
            else:
                self.favorites.append(name)
        elif key == "copy":
            new = self.ask_name(name[:56] + " (2)")
            if new:
                self.lib.items[new] = colors
        else:
            if key == "delete":
                if len(self.lib.items) == 1:
                    return self.warn(self.t("Нужен хотя бы один пресет.|Keep at least one preset."))
                if not self.confirm(
                    self.t("Удалить пресет и его привязки? |Delete preset and bindings? ") + name
                ):
                    return
                new = None
            else:
                new = self.ask_name(name)
                if not new:
                    return
                self.lib.items[new] = colors
            del self.lib.items[name]
            self.rules[:] = [
                [exe, new if n == name else n, p] for exe, n, p in self.rules if n != name or new
            ]
            if name in self.favorites:
                self.favorites.remove(name)
                if new:
                    self.favorites.append(new)
            if self.cfg.get("default") == name:
                self.cfg["default"] = new or next(iter(self.lib.items))
            if self.current == name:
                self.current = new or next(iter(self.lib.items))
                if not new:
                    self.editor.change(self.lib.items[self.current])
        self.library_changed()
        self.save()

    def profiles_page(self):
        t = self.t
        p = box(False, 30, 14)
        self.auto = QCheckBox(t("Автопереключение|Automatic switching"))
        self.auto.setChecked(self.cfg.get("auto", False))
        self.auto.toggled.connect(self.auto_changed)
        self.default = combo([])
        self.default.currentTextChanged.connect(lambda text: self.cfg.update(default=text))
        self.delay = QSpinBox()
        self.delay.setRange(2, 120)
        self.delay.setValue(self.cfg.get("delay", 4))
        self.delay.valueChanged.connect(lambda v: self.cfg.update(delay=v))
        self.process = combo([])
        self.process.setEditable(True)
        self.rule_preset = combo([])
        self.priority = QSpinBox()
        self.priority.setRange(0, 100)
        self.rules_view = QListWidget()
        self.rules_view.setSpacing(5)
        self.rules_view.itemDoubleClicked.connect(self.edit_rule)
        self.sim_exe = QLineEdit("javaw.exe")
        self.profile_result = label("", "muted")
        add(
            p,
            row(label(t("Профили приложений|App profiles"), "title"), None, self.auto),
            label(
                t(
                    "Задайте процесс или полный путь. Побеждает наибольший приоритет. Запись может прервать ввод. На реальном устройстве сначала примените пресет вручную.|Enter an executable or a full path. Highest priority wins. Writes may interrupt typing. On a real keyboard, apply a preset manually first."
                ),
                "muted",
                True,
            ),
            row(
                label(t("По умолчанию|Default")),
                (self.default, 1),
                label(t("Задержка, с|Delay, s")),
                self.delay,
            ),
            row(
                (self.process, 2),
                button("EXE…", self.browse),
                button("↻", self.refresh_processes),
                (self.rule_preset, 1),
                label(t("Приоритет|Priority")),
                self.priority,
                button(t("Добавить|Add"), self.add_rule, "primary"),
            ),
            (self.rules_view, 1),
            row(
                label(t("Тест в деморежиме|Demo process")),
                self.sim_exe,
                None,
                button(t("Удалить|Remove"), self.remove_rule),
            ),
            self.profile_result,
        )
        return p

    def refresh_processes(self):
        self.process.clear()
        self.process.addItems(windows.running())
        self.process.setEditText("")
        self.sim_exe.setEnabled(self.demo)

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(self, "EXE", "", "Windows (*.exe)")
        if path:
            self.process.setEditText(path)

    def add_rule(self):
        exe = self.process.currentText().strip()
        if not exe.lower().endswith(".exe"):
            return self.warn(self.t("Укажите файл EXE|Specify an EXE file"))
        rule = [exe, self.rule_preset.currentText(), self.priority.value()]
        for index, (program, preset, _) in enumerate(self.rules):
            if (program.casefold(), preset) == (exe.casefold(), rule[1]):
                self.rules[index] = rule
                break
        else:
            self.rules.append(rule)
        self.refresh_rules()
        self.save()

    def edit_rule(self, item):
        exe, preset, priority = self.rules[self.rules_view.row(item)]
        self.process.setEditText(exe)
        self.rule_preset.setCurrentText(preset)
        self.priority.setValue(priority)

    def remove_rule(self):
        index = self.rules_view.currentRow()
        if index >= 0:
            self.rules.pop(index)
            self.refresh_rules()
            self.save()

    def refresh_rules(self):
        self.rules_view.clear()
        for exe, name, p in self.rules:
            self.rules_view.addItem(f"{p:03}      {exe}     →     {name}")

    def auto_changed(self, on):
        self.cfg["auto"] = on
        self.switch = windows.Switch()
        if not on and self.worker:
            self.worker.cancel_auto()
        self.save()

    def poll_profile(self):
        if not self.auto.isChecked() or not self.status or not self.worker.authorized:
            return
        exe = self.sim_exe.text() if self.demo else windows.active()
        name = self.switch.poll(exe, self.rules, self.default.currentText(), self.delay.value())
        if name in self.lib.items:
            self.profile_result.setText(f"{exe[-65:]}   →   {name}")
            self.send(Request(277, self.lib.items[name]), True)

    def settings_page(self):
        t = self.t
        p = box(False, 28, 18)
        self.mock = QCheckBox(t("Деморежим • Mock HID|Demo mode • Mock HID"))
        self.mock.setChecked(self.demo)
        self.mock.toggled.connect(self.toggle_demo)
        self.simulate = button("", self.sim_connection)
        language = combo(["Русский", "English"], int(self.en), self.language)
        tray = QCheckBox(t("При закрытии сворачивать в трей|Close to system tray"))
        tray.setChecked(self.cfg.get("to_tray", True))
        tray.toggled.connect(lambda v: self.cfg.update(to_tray=v))
        start = QCheckBox(t("Запускать вместе с Windows|Start with Windows"))
        start.setChecked(self.cfg.get("startup", False))
        start.setEnabled(sys.platform == "win32")
        start.toggled.connect(lambda v: self.startup(start, v))
        add(
            p,
            label(t("Настройки|Settings"), "title"),
            row(self.mock, None, self.simulate),
            label(
                t(
                    "Отключите деморежим для поиска обычной AULA F75. При конфликте закройте официальную утилиту, включая значок в трее. Bluetooth может потребовать несколько минут для записи.|Turn off demo mode to find the standard F75. Close the official AULA tray utility if access fails. Bluetooth writes may take minutes."
                ),
                "muted",
                True,
            ),
            row(
                label(t("Язык|Language")),
                language,
                button(t("Акцентный цвет|Accent color"), self.choose_accent),
            ),
            tray,
            start,
            label(
                t("Локальные данные и резервные копии|Local data and backups"),
                "subtitle",
            ),
            label(str(storage.ROOT), "muted", True),
            None,
            button(t("Завершить приложение|Quit application"), self.quit_studio),
        )
        return p

    def startup(self, check, value):
        try:
            windows.autostart(value)
        except OSError as exc:
            check.blockSignals(True)
            check.setChecked(not value)
            check.blockSignals(False)
            self.warn(exc)
            return
        self.cfg["startup"] = value
        self.save()

    def language(self, i):
        self.en = bool(i)
        self.cfg["lang"] = "en" if i else "ru"
        self.save()
        self.stop_audio()
        self.image = None
        self.build()
        self.navigate(6)

    def choose_accent(self):
        self.accent = self.cfg["accent"] = choose(self, self.accent)
        self.setStyleSheet(theme(self.accent))
        self.navigate(6)
        self.save()

    def toggle_demo(self, on):
        if self.worker.is_alive():
            self.worker.stop()
            self.mock.setEnabled(False)
            self.simulate.setEnabled(False)
            from PySide6.QtCore import QTimer

            QTimer.singleShot(100, lambda: self.toggle_demo(on))
            return
        if self.closing:
            return
        self.mock.setEnabled(True)
        self.demo = self.cfg["demo"] = on
        self.auto.setChecked(False)
        self.connect_device()
        self.save()

    def sim_connection(self):
        if self.status:
            self.worker.stop()
            self.status = None
            self.update_status()
        elif not self.worker.is_alive():
            self.connect_device()
