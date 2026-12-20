import time
import numpy as np

from video.video_pipeline import VideoPipeline


def test_video_pipeline_metrics_and_jpeg_encoding(qapp):
    pipe = VideoPipeline(target_fps=60, jpeg_quality=80)
    portrait = np.zeros((320, 180, 3), dtype=np.uint8)
    portrait[:, :, 0] = 200  # simple test matrix (unit test only)

    t0 = time.monotonic() - 0.01
    seq1 = pipe.submit_frame(portrait, capture_ts=t0, source="unit_test", hw_accel="none")
    time.sleep(0.02)
    seq2 = pipe.submit_frame(portrait, capture_ts=time.monotonic(), source="unit_test", hw_accel="none")
    pipe.record_drop(2)

    assert seq2 == seq1 + 1
    m = pipe.metrics()
    assert m.connected is True
    assert m.width == 180 and m.height == 320
    assert m.orientation == "Portrait"
    assert m.total_frames == 2
    assert m.dropped_frames == 2
    assert m.fps > 0.0

    jseq, jpeg = pipe.wait_for_jpeg(-1, timeout=0.5)
    assert jseq == seq2
    assert jpeg[:2] == b"\xff\xd8"  # valid JPEG SOI marker

    pipe.clear()
    assert pipe.metrics().connected is False
