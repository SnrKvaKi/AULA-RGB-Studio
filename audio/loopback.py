"""Only WASAPI output loopbacks are exposed. A worker owns the PortAudio context."""

import sys
from queue import SimpleQueue
from threading import Event, Thread

import numpy as np


class Analyzer:
    def __init__(self, rate, size=2048):
        self.window = np.hanning(size)
        freq = np.fft.rfftfreq(size, 1 / rate)
        self.index = np.clip(np.searchsorted(np.geomspace(35, 16000, 31), freq) - 1, 0, 29)
        self.values = np.zeros(30)

    def update(self, mono, sensitivity=1, smoothing=0.55, decay=0.12):
        fft = np.abs(np.fft.rfft((mono - mono.mean()) * self.window)) * 4 / len(mono)
        levels = np.zeros(30)
        np.maximum.at(levels, self.index, fft)
        target = np.clip(np.sqrt(levels * sensitivity * 4), 0, 1)
        self.values = np.maximum(
            self.values - decay, self.values * smoothing + target * (1 - smoothing)
        )
        return self.values


class Loopback(Thread):
    def __init__(self, device=None):
        super().__init__(daemon=True)
        self.device = device
        self.stop_event = Event()
        self.events = SimpleQueue()
        self.bands = np.zeros(30)
        self.params = (1, 0.55, 0.12)

    def run(self):
        try:
            if sys.platform != "win32":
                raise RuntimeError("WASAPI • Windows 10/11")
            import pyaudiowpatch as pa

            with pa.PyAudio() as api:
                outputs = {d["name"]: d for d in api.get_loopback_device_info_generator()}
                if self.device is None:
                    self.events.put(("devices", list(outputs)))
                    return
                dev = outputs[self.device] if self.device else api.get_default_wasapi_loopback()
                if not dev.get("isLoopbackDevice"):
                    raise RuntimeError("Not WASAPI loopback")
                rate, channels = (
                    int(dev["defaultSampleRate"]),
                    int(dev["maxInputChannels"]),
                )
                analyzer = Analyzer(rate)
                with api.open(
                    format=pa.paFloat32,
                    channels=channels,
                    rate=rate,
                    input=True,
                    input_device_index=dev["index"],
                    frames_per_buffer=2048,
                ) as stream:
                    self.events.put(("playing", dev["name"]))
                    while not self.stop_event.is_set():
                        data = stream.read(2048, exception_on_overflow=False)
                        mono = (
                            np.frombuffer(data, dtype=np.float32).reshape(-1, channels).mean(axis=1)
                        )
                        self.bands = analyzer.update(mono, *self.params)
        except Exception as exc:
            self.events.put(("error", str(exc)))
