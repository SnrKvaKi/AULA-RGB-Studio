"""One owner per HID session. No raw writes, no automatic replay after disconnect."""

from dataclasses import dataclass
from queue import SimpleQueue
from threading import Condition, Thread
from time import monotonic, sleep, time_ns

import open_aula_f75_api as aula

from core.layout import NAMES
from presets.storage import read, write


@dataclass(frozen=True)
class Request:
    effect: int
    colors: tuple = ()
    tint: tuple | None = None

    def __post_init__(self):
        if self.effect not in aula.EFFECTS:
            raise ValueError("Unknown effect")
        if self.tint is not None:
            if self.effect not in aula.COLOR_EFFECTS or (
                self.tint != ()
                and (
                    len(self.tint) != 3
                    or any(type(c) is not int or not 0 <= c <= 255 for c in self.tint)
                )
            ):
                raise ValueError("Unsupported effect color")
        if self.colors:
            if self.effect != 277 or len(self.colors) != len(NAMES):
                raise ValueError("Invalid frame")
            if any(
                len(c) != 3 or any(type(v) is not int or not 0 <= v <= 255 for v in c)
                for c in self.colors
            ):
                raise ValueError("Invalid color")
        elif self.effect == 277:
            raise ValueError("Missing colors")


class RealHID:
    demo = False

    def __init__(self):
        self.kb = aula.connect()
        try:
            self.check()
        except Exception:
            self.close()
            raise

    def check(self):
        model = self.kb.uuid(2)
        if model is None and self.kb.name == "USB":
            sleep(0.4)
            model = self.kb.uuid(2)
        if model != aula.F75_UUID:
            raise aula.AulaError("F75 UUID mismatch / timeout")

    def info(self):
        return self.read_retry(self.kb.info)

    def read_retry(self, read):
        # A USB feature report can be temporarily unavailable during firmware refresh.
        for delay in (0.18, 0.4, 0.7):
            try:
                return read()
            except (aula.AulaError, OSError):
                if self.kb.name != "USB":
                    raise
                sleep(delay)
        return read()

    def usb_frame(self, colors):
        try:
            self.kb.set_key_colors(colors)
        except (aula.AulaError, OSError):
            # A missing acknowledgement is not proof of failure. Never replay a write.
            sleep(1)
            self.check()
            if self.read_retry(self.kb.get_key_colors) != colors:
                raise
        if self.read_retry(self.kb.info)["light_effect"] != 277:
            sleep(1)
            self.check()
            try:
                self.kb.set_light_effect(277)
            except (aula.AulaError, OSError):
                sleep(1)
                if self.info()["light_effect"] != 277:
                    raise
        if self.info()["light_effect"] != 277 or self.read_retry(self.kb.get_key_colors) != colors:
            raise aula.AulaError("F75 RGB read-back mismatch")

    def backup(self, directory):
        self.check()
        basic = self.kb.get_basic()
        if not aula.valid(basic):
            raise aula.AulaError("Invalid settings")
        colors = self.kb.get_color_table()
        planes = self.kb.get_key_planes()
        if len(colors or []) != (512 if self.kb.name == "USB" else 490) or len(planes or []) != 378:
            raise aula.AulaError("Incomplete backup")
        snapshot = dict(
            model=aula.F75_UUID,
            connection=self.kb.name,
            basic=basic,
            colors=colors,
            planes=planes,
        )
        path = directory / f"f75-{time_ns()}.json"
        write(path, snapshot)
        if read(path) != snapshot:
            raise OSError("Backup verification failed")
        return path

    def apply(self, request):
        self.check()
        if request.colors:
            colors = dict(zip(NAMES, request.colors, strict=True))
            if self.kb.name == "USB":
                return self.usb_frame(colors)
            self.kb.set_key_colors(colors)
            self.kb.set_light_effect(277)
        else:
            if request.tint is not None:
                if request.tint:
                    self.kb.set_effect_color(request.effect, request.tint)
                self.kb.set_effect_multicolor(request.effect, not request.tint)
            self.kb.set_light_effect(request.effect)

    def close(self):
        self.kb.close()


class MockHID:
    demo = True

    def __init__(self):
        self.current = None

    def info(self):
        return dict(
            connection="Mock HID",
            battery=None,
            light_effect=self.current.effect if self.current else 0,
        )

    def apply(self, request):
        self.current = request

    def close(self):
        self.current = None


class Worker(Thread):
    """The UI consumes events on its own timer. Stop waits for in-flight API calls."""

    def __init__(self, factory, directory, interval=4, poll=5):
        super().__init__(name="F75 HID")
        self.factory = factory
        self.directory = directory
        self.interval, self.poll = interval, poll
        self.events = SimpleQueue()
        self.lock = Condition()
        self.pending = None
        self.connected = self.authorized = self.stopping = False
        self.session = 0
        self.consent = False

    def submit(self, request, session, consent=False, automatic=False):
        with self.lock:
            if self.stopping or not self.connected or self.session != session:
                return False
            if not (self.authorized or consent or self.consent):
                return False
            self.consent |= consent
            self.pending = (request, automatic)
            self.lock.notify()
            return True

    def cancel_edits(self):
        with self.lock:
            if self.pending and not self.pending[1]:
                self.pending = None

    def cancel_auto(self):
        with self.lock:
            if self.pending and self.pending[1]:
                self.pending = None

    def stop(self):
        with self.lock:
            self.pending = None
            self.stopping = True
            self.lock.notify()

    def run(self):
        while not self.stopping:
            device = None
            try:
                device = self.factory()
                status = device.info()
                with self.lock:
                    self.session += 1
                    self.connected = True
                    self.authorized = device.demo
                self.events.put(("online", (self.session, status)))
                self.serve(device, status)
            except Exception as exc:
                self.events.put(("offline", str(exc)))
            finally:
                with self.lock:
                    self.consent = self.connected = self.authorized = False
                    self.pending = None
                if device:
                    try:
                        device.close()
                    except Exception as exc:
                        self.events.put(("offline", str(exc)))
            with self.lock:
                self.lock.wait_for(lambda: self.stopping, self.poll)

    def serve(self, device, status):
        last = None
        next_write = 0
        next_poll = monotonic() + self.poll
        while True:
            with self.lock:
                if self.stopping:
                    return
                now = monotonic()
                if self.pending and now >= next_write:
                    request, _ = self.pending
                    self.pending = None
                elif now >= next_poll:
                    request = None
                else:
                    due = min(next_write, next_poll) if self.pending else next_poll
                    self.lock.wait(due - now)
                    continue
            if request is None:
                status = device.info()
                if last and status["light_effect"] != last.effect:
                    last = None
                self.events.put(("status", status))
                next_poll = monotonic() + self.poll
                continue
            if not self.authorized:
                self.events.put(("backup", None))
                path = device.backup(self.directory)
                with self.lock:
                    self.authorized = True
                    if self.stopping:
                        return
                    if self.pending:
                        request, _ = self.pending
                        self.pending = None
                self.events.put(("saved", str(path)))
            if request == last:
                self.events.put(("unchanged", None))
                continue
            if self.stopping:
                return
            self.events.put(("writing", None))
            usb = status["connection"] == "USB"
            delay = self.interval if usb or device.demo else max(4, self.interval)
            try:
                device.apply(request)
            except (aula.AulaError, OSError) as exc:
                if not usb:
                    raise
                # Distinguish a failed write from loss of the validated handle.
                sleep(1)
                device.check()
                status = device.info()
                last = None
                next_write = monotonic() + delay
                next_poll = monotonic() + self.poll
                self.events.put(("failed", str(exc)))
                continue
            last = request
            next_write = monotonic() + delay
            next_poll = monotonic() + self.poll
            self.events.put(("simulated" if device.demo else "applied", request.effect))
