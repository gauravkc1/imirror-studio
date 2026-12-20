from app.config import AppConfig
from ui.main_window import MainWindow


def test_main_window_instantiates_and_navigates(qapp):
    win = MainWindow(AppConfig())
    for page in ("dashboard", "mirroring", "audio", "streaming", "recording", "devices", "settings", "about"):
        win.navigate_to(page)
    assert len(win.audio_mixer_page.strips) == 6
    win.close()
