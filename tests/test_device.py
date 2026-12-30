import time
from threading import Event
from unittest.mock import Mock, call

import open_aula_f75_api as aula
import pytest

from core.layout import BLACK, NAMES
from hardware.device import MockHID, RealHID, Request, Worker
from presets.storage import read


def wait(worker, event):
    until = time.monotonic() + 3
    while True:
        kind, value = worker.events.get(timeout=max(0, until - time.monotonic()))
        if kind == event:
            return value


def test_only_verified_api(monkeypatch, tmp_path):
    kb = Mock(name="keyboard")
    kb.name = "USB"
    monkeypatch.setattr(aula, "connect", lambda: kb)
    kb.uuid.return_value = 3298534884188
    with pytest.raises(aula.AulaError):
        RealHID()
    kb.close.assert_called_once()
    kb.uuid.return_value = aula.F75_UUID
    kb.get_basic.return_value = [0] * 126 + [90, 165]
    kb.get_color_table.return_value = [0] * 512
    kb.get_key_planes.return_value = [0] * 378
    device = RealHID()
    assert len(read(device.backup(tmp_path))["planes"]) == 378
    device.apply(Request(277, BLACK))
    assert kb.method_calls[-2:] == [
        call.set_key_colors(dict(zip(NAMES, BLACK))),
        call.set_light_effect(277),
    ]
    kb.get_key_planes.return_value = None
    with pytest.raises(aula.AulaError):
        device.backup(tmp_path)
    kb.uuid.return_value = None
    with pytest.raises(aula.AulaError):
        device.apply(Request(2))
    kb.set_light_effect.assert_called_once()


def test_latest_request(tmp_path):
    started = Event()
    release = Event()
    writes = []

    class Slow(MockHID):
        def apply(self, r):
            writes.append((r.effect, time.monotonic()))
            started.set()
            release.wait(2)
            super().apply(r)

    w = Worker(Slow, tmp_path, 0.08)
    w.start()
    try:
        session, _ = wait(w, "online")
        assert w.submit(Request(1), session)
        assert started.wait(1)
        for i in [2, 3, 4]:
            assert w.submit(Request(i), session)
        release.set()
        wait(w, "simulated")
        wait(w, "simulated")
        assert w.submit(Request(4), session)
        wait(w, "unchanged")
        assert [x[0] for x in writes] == [1, 4]
        assert writes[1][1] - writes[0][1] >= 0.075
    finally:
        release.set()
        w.stop()
        w.join(2)
    assert not w.is_alive() and not w.submit(Request(0), session)


def test_no_backup_no_write(tmp_path):
    class Failed(MockHID):
        demo = False

        def backup(self, directory):
            raise OSError("disk")

    device = Failed()
    device.apply = Mock()
    device.close = Mock()
    w = Worker(lambda: device, tmp_path, poll=0.05)
    w.start()
    try:
        session, _ = wait(w, "online")
        assert not w.submit(Request(1), session)
        assert w.submit(Request(1), session, True)
        assert wait(w, "offline") == "disk"
        new, _ = wait(w, "online")
        assert new != session
        assert not w.submit(Request(1), session, True)
        device.close.assert_called_once()
        device.apply.assert_not_called()
    finally:
        w.stop()
        w.join(2)


def test_disconnect(tmp_path):
    class Unplugged(MockHID):
        def apply(self, r):
            raise OSError("gone")

    w = Worker(Unplugged, tmp_path, poll=0.05)
    w.start()
    try:
        session, _ = wait(w, "online")
        w.submit(Request(2), session)
        assert wait(w, "offline") == "gone"
        new, _ = wait(w, "online")
        assert new > session and w.pending is None
    finally:
        w.stop()
        w.join(2)


def test_effect_palette():
    with pytest.raises(ValueError):
        Request(15, tint=(1, 2, 3))
    backend = RealHID.__new__(RealHID)
    backend.kb = Mock()
    backend.kb.uuid.return_value = aula.F75_UUID
    backend.apply(Request(2, tint=(20, 30, 40)))
    assert backend.kb.method_calls[-3:] == [
        call.set_effect_color(2, (20, 30, 40)),
        call.set_effect_multicolor(2, False),
        call.set_light_effect(2),
    ]
