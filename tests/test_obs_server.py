import json
import urllib.request

from networking.websocket_server import compute_accept_key
from streaming.obs_server import OBSLocalServer
from video.video_pipeline import VideoPipeline


def test_rfc6455_accept_key():
    # RFC 6455 official test vector
    assert compute_accept_key("dGhlIHNhbXBsZSBub25jZQ==") == "s3pPLMBiTxaQ9kYGzzhZRbK+xOo="


def test_obs_http_server_serves_page_and_status():
    pipe = VideoPipeline()
    srv = OBSLocalServer(
        video_pipeline=pipe,
        host="127.0.0.1",
        port=0,  # ephemeral free port
        status_provider=lambda: {"receiver_state": "listening"},
    )
    assert srv.start() is True
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{srv.port}/obs/", timeout=3) as r:
            html = r.read().decode("utf-8")
            assert r.status == 200
            assert "/obs/stream.mjpg" in html
            assert f"ws://127.0.0.1:{srv.ws_server.port}/audio" in html

        with urllib.request.urlopen(f"http://127.0.0.1:{srv.port}/obs/status", timeout=3) as r:
            data = json.loads(r.read().decode("utf-8"))
            assert data["video_connected"] is False
            assert data["receiver_state"] == "listening"
    finally:
        srv.stop()
