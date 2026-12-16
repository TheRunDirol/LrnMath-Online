"""Short local preview and UI sounds; generated WAVs never leave the device."""
import math
import tempfile
import time
import wave
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QUrl
from PySide6.QtMultimedia import QSoundEffect
from PySide6.QtWidgets import QAbstractButton


class SoundManager(QObject):
    TONES = {
        "click": (660, .045), "correct": (880, .12), "incorrect": (220, .16),
        "test_complete": (660, .12), "xp": (740, .1), "level_up": (880, .2),
        "achievement": (990, .22), "notification": (784, .16),
    }

    def __init__(self, db):
        super().__init__()
        self.db = db
        self._effects = {}
        self._files = {}
        self._last_click=0.0

    def install(self, application):
        application.installEventFilter(self)

    def eventFilter(self, watched, event):
        if isinstance(watched,QAbstractButton) and event.type()==QEvent.Type.MouseButtonPress:
            now=time.monotonic()
            if now-self._last_click>.08:
                self._last_click=now; self.play("click")
        return False

    def _wav_path(self, name):
        path = Path(tempfile.gettempdir()) / "lrnmath-ui-sounds" / f"{name}.wav"
        if path.exists(): return path
        path.parent.mkdir(parents=True, exist_ok=True)
        frequency, duration = self.TONES[name]
        rate, amplitude = 22050, 7000
        frames = int(rate * duration)
        with wave.open(str(path), "wb") as wav:
            wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(rate)
            samples = bytearray()
            for i in range(frames):
                fade = min(1.0, i / 250, (frames - i) / 600)
                value = int(amplitude * max(0, fade) * math.sin(2 * math.pi * frequency * i / rate))
                samples.extend(int(value).to_bytes(2, "little", signed=True))
            wav.writeframes(samples)
        return path

    def play(self, name):
        prefs = self.db.get_json_setting("ui_preferences", {}) or {}
        if not prefs.get("sound_enabled", True) or not (prefs.get("sound_effects", {}).get(name, True)):
            return False
        effect = self._effects.get(name)
        if effect is None:
            effect = QSoundEffect(self)
            effect.setSource(QUrl.fromLocalFile(str(self._wav_path(name))))
            self._effects[name] = effect
        effect.setVolume(max(0, min(100, int(prefs.get("sound_volume", 65)))) / 100)
        effect.play()
        return True

    def stop_all(self):
        for effect in self._effects.values():effect.stop()
