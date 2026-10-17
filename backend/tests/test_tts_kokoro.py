from app.services import tts_kokoro


def test_speed_setting_is_parsed_and_clamped():
    assert tts_kokoro.speed_from_setting("1") == 1.0
    assert tts_kokoro.speed_from_setting("1.25") == 1.25
    assert tts_kokoro.speed_from_setting("9") == 1.5
    assert tts_kokoro.speed_from_setting("0.1") == 0.6
    assert tts_kokoro.speed_from_setting("fast") == 1.0


def test_available_is_false_when_a_package_is_missing(monkeypatch):
    monkeypatch.setattr(tts_kokoro.importlib.util, "find_spec", lambda name: None)
    assert tts_kokoro.available() is False
