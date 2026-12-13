from ui import sound_manager as module
from ui.sound_manager import SoundManager


class PreferencesDB:
    def __init__(self, preferences):
        self.preferences = preferences

    def get_json_setting(self, key, default=None):
        return self.preferences if key == "ui_preferences" else default


class FakeEffect:
    def __init__(self, parent):
        self.volume = None
        self.played = False

    def setSource(self, _source):
        pass

    def setVolume(self, volume):
        self.volume = volume

    def play(self):
        self.played = True


def test_global_sound_setting_controls_every_effect(monkeypatch):
    monkeypatch.setattr(module, "QSoundEffect", FakeEffect)
    manager = SoundManager(PreferencesDB({
        "sound_enabled": True,
        "sound_volume": 42,
        # Old per-effect values are deliberately ignored by the one shared control.
        "sound_effects": {"achievement": False},
    }))
    monkeypatch.setattr(manager, "_wav_path", lambda _name: "preview.wav")
    assert manager.play("achievement") is True
    effect = manager._effects["achievement"]
    assert effect.played is True
    assert effect.volume == 0.42


def test_global_disable_prevents_all_sound_effects(monkeypatch):
    monkeypatch.setattr(module, "QSoundEffect", FakeEffect)
    manager = SoundManager(PreferencesDB({"sound_enabled": False, "sound_volume": 100}))
    monkeypatch.setattr(manager, "_wav_path", lambda _name: "preview.wav")
    assert manager.play("correct") is False
    assert manager._effects == {}
