import numpy as np
import open_aula_f75_api as aula
from PIL import Image
from PIL.ImageQt import ImageQt
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QCheckBox, QColorDialog, QFileDialog, QWidget

from audio.loopback import Loopback
from core import images
from core.layout import BLACK
from effects.render import animate, visualize
from hardware.device import Request
from presets.storage import rgb
from ui.widgets import add, box, button, choose, combo, control, label, row


class Spectrum(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(110)
        self.values = np.zeros(30)

    def paintEvent(self, e):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            width = self.width() / len(self.values)
            for i, v in enumerate(self.values):
                p.setBrush(QColor.fromHsvF(0.42 + i * 0.008, 0.6, 0.87))
                h = max(3, v * 100)
                p.drawRoundedRect(int(i * width), int(105 - h), int(width - 5), int(h), 4, 4)


class Media:
    def image_panel(self):
        t = self.t
        p = box(False, 18, 10)
        self.transform_controls = {}
        self.offset = [0.0, 0.0]
        self.adjusted = None
        self.image_timer = QTimer(p)
        self.image_timer.setSingleShot(True)
        self.image_timer.timeout.connect(self.render_image)
        add(
            p,
            label(t("Изображение|Image"), "subtitle"),
            button(t("Открыть файл|Open image"), self.open_image, "primary", "pic"),
            button(t("Вписать|Fit to keyboard"), self.fit),
        )
        self.sample_mode = combo(
            [t("Центр клавиши|Key center"), t("Среднее по области|Area average")],
            0,
            self.queue_image,
        )
        self.flip_x = QCheckBox(t("По горизонтали|Horizontal"))
        self.flip_y = QCheckBox(t("По вертикали|Vertical"))
        for check in [self.flip_x, self.flip_y]:
            check.toggled.connect(self.queue_image)
        add(p, self.sample_mode)
        for key, title, start, lo, hi in [
            ("zoom", "Масштаб|Zoom", 100, 5, 700),
            ("angle", "Поворот|Rotation", 0, -180, 180),
            ("brightness", "Яркость|Brightness", 100, 0, 200),
            ("saturation", "Насыщенность|Saturation", 100, 0, 200),
            ("contrast", "Контраст|Contrast", 100, 0, 200),
            ("opacity", "Прозрачность слоя|Overlay transparency", 55, 0, 100),
        ]:
            self.transform_controls[key] = control(
                p,
                t(title),
                start,
                lo,
                hi,
                self.queue_image,
                "°" if key == "angle" else "%",
            )
        self.image_edit = button(t("В редактор RGB|Edit sampled colors"), self.transfer_image)
        add(
            p,
            label(t("Отразить|Mirror"), "subtitle"),
            self.flip_x,
            self.flip_y,
            self.image_edit,
            None,
        )
        return p

    def open_image(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Image", "", "Images (*.png *.jpg *.jpeg *.bmp *.webp)"
        )
        if path:
            self.load_image(path)

    def load_image(self, path):
        try:
            source = images.load(path)
        except (ValueError, OSError, Image.DecompressionBombError, SyntaxError) as exc:
            self.warn(self.t("Не удалось открыть изображение. |Cannot open image. ") + str(exc))
            return
        self.image = source
        self.adjusted = None
        self.fit()
        self.navigate(1)
        self.schedule()

    def fit(self):
        self.offset = [0.0, 0.0]
        self.transform_controls["angle"].setValue(0)
        self.transform_controls["zoom"].setValue(100)
        self.flip_x.setChecked(False)
        self.flip_y.setChecked(False)
        self.queue_image()

    def move_image(self, x, y):
        self.offset[0] += x
        self.offset[1] += y
        self.queue_image()

    def zoom_image(self, factor):
        z = self.transform_controls["zoom"]
        z.setValue(round(z.value() * factor))

    def queue_image(self, *_):
        if not self.image_timer.isActive():
            self.image_timer.start(18)

    def render_image(self):
        if self.page != 1:
            return
        self.image_edit.setEnabled(self.image is not None)
        if self.image is None:
            self.board.colors = BLACK
            return
        cfg = {k: w.value() for k, w in self.transform_controls.items()}
        params = tuple(cfg[k] for k in ("brightness", "saturation", "contrast"))
        if self.adjusted is None or params != self.adjusted[0]:
            self.adjusted = (params, images.adjust(self.image, *params))
        canvas = images.render(
            self.adjusted[1],
            *self.offset,
            cfg["zoom"] / 100,
            cfg["angle"],
            self.flip_x.isChecked(),
            self.flip_y.isChecked(),
        )
        previous = self.board.colors
        self.board.colors = images.sample(canvas, self.sample_mode.currentIndex())
        if (
            previous != self.board.colors
            and not self.image_timer.isActive()
            and not self.navigating
        ):
            self.schedule()
        self.board.overlay = ImageQt(canvas)
        self.board.opacity = 1 - cfg["opacity"] / 100
        self.board.update()

    def transfer_image(self):
        self.render_image()
        self.editor.change(self.board.colors)
        self.brightness.setValue(100)
        self.navigate(0)

    def colors_row(self, p):
        buttons = []
        for color in self.palette[:4]:

            def change(b):
                b.value = choose(self, b.value)
                b.setStyleSheet("background:" + b.value)

            b = button("", None)
            b.value = color
            b.setStyleSheet("background:" + color)
            b.clicked.connect(lambda _, b=b: change(b))
            buttons.append(b)
        add(p, label(self.t("Палитра|Palette")), row(*buttons))
        return buttons

    def effects_panel(self):
        t = self.t
        p = box(False, 18, 12)
        names = [
            "Статический цвет|Static",
            "Дыхание|Breathing",
            "Радужная волна|Rainbow",
            "Переливание|Color shift",
            "Горизонтальная волна|Horizontal wave",
            "Вертикальная волна|Vertical wave",
            "Радиальная волна|Radial wave",
            "Огонь|Fire",
            "Дождь|Rain",
            "Северное сияние|Aurora",
            "Мерцание|Twinkle",
            "Смена градиентов|Moving gradient",
        ]
        self.fx = combo(list(map(t, names)), 2)
        self.codes = [k for k in aula.EFFECTS if k != 277]
        ru = [
            "Выкл.",
            "Постоянный",
            "Дыхание",
            "Радуга",
            "Всплеск",
            "Дождь",
            "Рябь",
            "Звёзды",
            "Поток",
            "Волна",
            "След",
            "Синусоида",
            "Вихрь",
            "Водопад",
            "Цветение",
        ]
        self.hardware = combo(
            [
                str(k) + "  ·  " + (aula.EFFECTS[k] if self.en else ru[i])
                for i, k in enumerate(self.codes)
            ],
            2,
        )
        self.destination = combo([t("На клавиатуре|On keyboard"), t("На экране|Screen preview")])
        add(p, label(t("Эффекты|Effects"), "subtitle"), self.destination)
        self.native = box(gap=14)
        self.tint = None
        self.tint_btn = button("", self.choose_tint)
        self.native_note = label("", "muted", True)
        self.hw_apply = button(t("Применить|Apply"), self.apply_native, "primary")
        self.factory_colors = button(
            t("Цвета клавиатуры|Built-in colors"), lambda: self.set_tint(())
        )
        add(
            self.native,
            self.hardware,
            self.native_note,
            self.tint_btn,
            self.factory_colors,
            self.hw_apply,
        )
        preview = box(gap=12)
        self.preview_panel = preview
        add(p, self.native, preview, None)
        self.hardware.currentIndexChanged.connect(self.native_changed)
        self.destination.currentIndexChanged.connect(self.effect_view)
        add(preview, self.fx)
        root = p
        p = preview
        self.fx_colors = self.colors_row(p)
        self.fx_speed = control(p, t("Скорость|Speed"), 100, 10, 300)
        self.fx_bright = control(p, t("Яркость|Brightness"), 95)
        self.fx_intense = control(p, t("Интенсивность|Intensity"), 100)
        self.fx_size = control(p, t("Масштаб|Scale"), 100, 10, 400)
        self.reverse = QCheckBox(t("Обратное направление|Reverse direction"))
        add(p, self.reverse, button(t("Кадр в редактор|Edit still frame"), self.freeze_frame))
        self.native_changed()
        return root

    def freeze_frame(self):
        self.editor.change(self.board.colors)
        self.brightness.setValue(100)
        self.navigate(0)
        self.schedule()

    def effect_view(self):
        software = self.destination.currentIndex() == 1
        self.native.setVisible(not software)
        self.preview_panel.setVisible(software)
        self.sync.setVisible(not software)
        self.debounce.stop()
        self.native_preview()
        self.refresh()

    def native_changed(self, index=None):
        self.tint = None
        self.native_preview()
        if type(index) is int:
            self.schedule()

    def choose_tint(self):
        c = QColorDialog.getColor(QColor(*(self.tint or self.board.brush)), self)
        if c.isValid():
            self.set_tint(c.getRgb()[:3])

    def set_tint(self, color):
        self.tint = color
        self.native_preview()
        self.schedule()

    def native_preview(self):
        code = self.codes[self.hardware.currentIndex()]
        supported = code in aula.COLOR_EFFECTS
        self.tint_btn.setVisible(supported)
        self.factory_colors.setVisible(supported)
        self.tint_btn.setText(
            self.t("Выбрать цвет|Choose color")
            if not self.tint
            else QColor(*self.tint).name().upper()
        )
        self.tint_btn.setStyleSheet(
            "background:"
            + QColor(*self.tint).name()
            + ";color:"
            + ("#111" if QColor(*self.tint).lightness() > 130 else "white")
            if self.tint
            else ""
        )
        self.native_note.setText(
            self.t("Один свой цвет или встроенные цвета.|Single custom color or built-in colors.")
            if supported
            else self.t("Этот режим не поддерживает выбор цвета.|This mode has no custom color.")
        )
        if self.page == 2 and self.destination.currentIndex() == 0:
            self.board.colors = (self.tint,) * 80 if self.tint else BLACK
            self.board.update()

    def apply_native(self):
        self.send(Request(self.codes[self.hardware.currentIndex()], tint=self.tint))

    def audio_panel(self):
        t = self.t
        p = box(False, 18, 12)
        self.devices = combo([t("Выход по умолчанию|Default output")])
        self.audio_mode = combo(
            [
                t(k)
                for k in [
                    "Эквалайзер|Spectrum",
                    "Бас|Bass pulse",
                    "Волны от центра|Center waves",
                    "Полосы частот|Frequency zones",
                    "Динамический градиент|Dynamic gradient",
                    "Вспышки|Beat flashes",
                ]
            ]
        )
        self.listen = button(
            t("Начать анализ|Start analysis"), self.toggle_audio, "primary", "audio"
        )
        self.audio_note = label("", "muted", True)
        add(
            p,
            label("WASAPI Loopback", "subtitle"),
            self.devices,
            self.listen,
            self.audio_note,
            self.audio_mode,
        )
        self.audio_colors = self.colors_row(p)
        self.gain = control(p, t("Чувствительность|Sensitivity"), 100, 1, 400)
        self.smooth = control(p, t("Сглаживание|Smoothing"), 55, 0, 98)
        self.decay = control(p, t("Затухание|Decay"), 12, 1, 100)
        self.glow = control(p, t("Интенсивность|Intensity"), 95)
        add(
            p,
            label(
                t(
                    "Только системный звук. Обработка локально без сохранения.|System output only. Processed locally without recording."
                ),
                "muted",
                True,
            ),
            None,
        )
        return p

    def list_audio(self):
        self.board.colors = BLACK
        if self.audio and self.audio.is_alive():
            return
        self.audio = Loopback()
        self.audio.start()

    def stop_audio(self):
        if self.audio:
            self.audio.stop_event.set()
        self.listen.setText(self.t("Начать анализ|Start analysis"))
        self.devices.setEnabled(True)
        self.spectrum.values = np.zeros(30)
        self.spectrum.update()
        if self.page == 3:
            self.board.colors = BLACK
            self.board.update()

    def toggle_audio(self):
        if self.audio and self.audio.is_alive():
            self.stop_audio()
            return
        self.audio = Loopback(self.devices.currentText() if self.devices.currentIndex() else "")
        self.devices.setEnabled(False)
        self.listen.setText(self.t("Остановить|Stop"))
        self.audio.start()

    def media_tick(self, now):
        if self.audio:
            while not self.audio.events.empty():
                kind, data = self.audio.events.get()
                if kind == "devices":
                    while self.devices.count() > 1:
                        self.devices.removeItem(1)
                    self.devices.addItems(data)
                else:
                    self.audio_note.setText(data)
                    if kind == "error":
                        self.stop_audio()
        if not self.isVisible() or self.isMinimized():
            return
        if self.page == 2 and self.destination.currentIndex() == 1:
            self.board.colors = animate(
                self.fx.currentIndex(),
                now,
                [rgb(b.value) for b in self.fx_colors],
                self.fx_speed.value() / 100,
                self.fx_bright.value() / 100,
                self.reverse.isChecked(),
                self.fx_intense.value() / 100,
                self.fx_size.value() / 100,
            )
        elif self.page == 3 and self.audio and not self.audio.stop_event.is_set():
            self.audio.params = (
                self.gain.value() / 100,
                self.smooth.value() / 100,
                self.decay.value() / 100,
            )
            self.spectrum.values = self.audio.bands
            self.spectrum.update()
            self.board.colors = visualize(
                self.audio_mode.currentIndex(),
                self.audio.bands,
                [rgb(b.value) for b in self.audio_colors],
                self.glow.value() / 100,
                now,
            )
        else:
            return
        self.board.update()
