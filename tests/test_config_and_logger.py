from pathlib import Path

from app.config import AppConfig, ConfigManager
from app.logger import setup_logging


def test_config_roundtrip_and_validation(tmp_path: Path):
    cfg_path = tmp_path / "config.json"
    cm = ConfigManager(cfg_path)
    cfg = cm.load()
    cfg.receiver.rtsp_port = 99999  # invalid -> should clamp to 7000
    cfg.streaming.obs_host = "0.0.0.0"  # must enforce 127.0.0.1
    cfg.audio.master_volume = 5.0  # should clamp to 1.5
    cfg.streaming.jpeg_quality = 10  # should clamp to 30
    cm.save()

    cm2 = ConfigManager(cfg_path)
    loaded = cm2.load()
    assert loaded.receiver.rtsp_port == 7000
    assert loaded.streaming.obs_host == "127.0.0.1"
    assert loaded.audio.master_volume == 1.5
    assert loaded.streaming.jpeg_quality == 30
    assert set(loaded.audio.channels.keys()) == {
        "iphone_audio",
        "iphone_mic",
        "teammate_voice",
        "windows_mic",
        "desktop_audio",
        "bluetooth_audio",
    }


def test_config_handles_corrupt_json(tmp_path: Path):
    cfg_path = tmp_path / "bad.json"
    cfg_path.write_text("{not valid json", encoding="utf-8")
    loaded = ConfigManager(cfg_path).load()
    assert isinstance(loaded, AppConfig)
    assert loaded.audio.sample_rate == 48000


def test_ring_buffer_logger(tmp_path: Path):
    handler = setup_logging("INFO", log_dir=tmp_path)
    handler.clear()
    import logging

    logger = logging.getLogger("imirror.test")
    logger.info("hello unit test")
    recent = handler.recent(5)
    assert any("hello unit test" in e.message for e in recent)
