import numpy as np

from app.config import AudioConfig
from audio.bluetooth_input import evaluate_bluetooth_guard
from audio.mixer import AudioMixerEngine, apply_soft_limiter, compute_levels_db
from audio.synchronizer import AudioRingBuffer, SyncDelayLine


def test_ring_buffer_fifo_and_underrun():
    rb = AudioRingBuffer(capacity_frames=100, channels=2)
    src = np.ones((40, 2), dtype=np.float32) * 0.25
    rb.write(src)
    assert rb.available_frames() == 40
    out = rb.read(60)
    assert out.shape == (60, 2)
    assert np.allclose(out[:40], 0.25)
    assert np.allclose(out[40:], 0.0)
    assert rb.underruns == 1


def test_sync_delay_line():
    dl = SyncDelayLine(sample_rate=1000, max_delay_ms=100, channels=2)
    dl.set_delay_ms(10)  # 10 frames
    impulse = np.zeros((20, 2), dtype=np.float32)
    impulse[0] = 1.0
    out = dl.process(impulse)
    assert np.allclose(out[:10], 0.0)
    assert np.allclose(out[10], 1.0)


def test_soft_limiter_prevents_clipping():
    hot = np.full((128, 2), 4.0, dtype=np.float32)
    limited = apply_soft_limiter(hot, ceiling_db=-1.0)
    ceiling = 10.0 ** (-1.0 / 20.0)
    assert float(np.max(np.abs(limited))) <= ceiling + 1e-6


def test_echo_guard_and_mixer_block():
    suppress, note = evaluate_bluetooth_guard(
        echo_guard_enabled=True,
        iphone_audio_active=True,
        iphone_audio_muted=False,
        bluetooth_active=True,
        bluetooth_muted=False,
    )
    assert suppress is True
    assert "duplicate" in note.lower()

    cfg = AudioConfig(buffer_size=256)
    mixer = AudioMixerEngine(cfg)
    mixer.set_channel_muted("iphone_audio", False)
    mixer.set_channel_muted("bluetooth_audio", False)
    mixer.push_external_audio("iphone_audio", np.full((256, 2), 0.3, dtype=np.float32))
    mixer.push_external_audio("bluetooth_audio", np.full((256, 2), 0.5, dtype=np.float32))

    # Bluetooth should be suppressed while iPhone audio is live
    block = mixer.process_block()
    assert block.shape == (256, 2)
    rms_db, peak_db = compute_levels_db(block)
    assert -15.0 < rms_db < -6.0
    assert peak_db <= -0.9
    snap = mixer.meter_snapshot()
    assert snap["bluetooth_audio"].suppressed_by_echo_guard is True
    assert snap["iphone_mic"].active is False
    assert snap["teammate_voice"].active is False
