from video.window_capture import _window_title_priority


def test_uxplay_settings_window_is_not_a_capture_target():
    assert _window_title_priority("uxplay-windows", "iMirror (PC)") == 0


def test_receiver_video_window_is_preferred_over_other_uxplay_windows():
    hint = "iMirror (PC)"

    assert _window_title_priority("UxPlay", hint) == 1
    assert _window_title_priority("Direct3D11 renderer", hint) == 2
    assert _window_title_priority("iMirror (PC) - AirPlay", hint) == 3

