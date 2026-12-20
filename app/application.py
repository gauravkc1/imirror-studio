"""Central application coordinator tying UI, AirPlay receiver, video, audio & OBS."""

from __future__ import annotations

import threading
from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication

from app.config import AppConfig, ConfigManager
from app.diagnostics import run_diagnostics
from app.logger import LogEntry, get_logger, get_ring_handler, setup_logging
from audio.device_manager import AudioDeviceManager
from audio.mixer import AudioMixerEngine
from networking.transport import list_ipv4_interfaces
from receiver.session_manager import AirPlaySessionManager, ReceiverStatus
from receiver.usb.device_detector import scan_apple_usb_devices
from streaming.audio_output import inspect_audio_output
from streaming.obs_server import OBSLocalServer
from streaming.virtual_camera import VirtualCameraBridge
from ui.main_window import MainWindow
from video.video_pipeline import VideoPipeline
from video.window_capture import UxPlayWindowCapturer

log = get_logger("application")


class IMirrorApplication(QObject):
    _log_signal = Signal(object)
    _diagnostics_ready = Signal(object)
    _devices_ready = Signal(object, str, object, object)

    def __init__(self, qt_app: QApplication) -> None:
        super().__init__()
        self.qt_app = qt_app
        self.config_manager = ConfigManager()
        self.config = self.config_manager.load()

        ring = setup_logging(self.config.general.log_level)
        log.info("Starting iMirror Studio...")

        self.video_pipeline = VideoPipeline(
            target_fps=self.config.video.target_fps,
            jpeg_quality=self.config.streaming.jpeg_quality,
        )
        self.window_capturer = UxPlayWindowCapturer(
            pipeline=self.video_pipeline,
            window_title_hint=self.config.receiver.receiver_name,
            target_fps=min(60, self.config.video.target_fps),
        )
        self.device_manager = AudioDeviceManager()
        self.obs_server = OBSLocalServer(
            video_pipeline=self.video_pipeline,
            host="127.0.0.1",
            port=self.config.streaming.obs_port,
            sample_rate=self.config.audio.sample_rate,
            status_provider=self._obs_status_extra,
        )
        self.vcam = VirtualCameraBridge(width=1280, height=720, fps=30)
        self.audio_mixer = AudioMixerEngine(
            config=self.config.audio,
            device_manager=self.device_manager,
            on_master_pcm16=self.obs_server.push_audio_pcm16,
        )
        self.session_manager = AirPlaySessionManager(
            config=self.config.receiver,
            max_width=self.config.video.max_width,
            max_height=self.config.video.max_height,
            max_fps=self.config.video.target_fps,
        )

        self._usb_devices = []
        self._usb_summary = "Not scanned yet."
        self._last_frame_seq = -1

        self.window = MainWindow(self.config)
        self._connect_signals()

        # Load recent logs & live cross-thread signals
        self._log_signal.connect(self.window.settings_page.append_log_entry)
        self._diagnostics_ready.connect(self.window.settings_page.set_diagnostics)
        self._devices_ready.connect(self._apply_devices_scan)
        rh = get_ring_handler()
        if rh is not None:
            for entry in rh.recent(200):
                self.window.settings_page.append_log_entry(entry)
            rh.add_listener(self._on_log_entry)

        # Populate initial UI state
        self.window.audio_mixer_page.populate_devices(self.device_manager, self.config.audio.channels)
        self.window.streaming_page.rec_dir_edit.setText(self.config.streaming.recording_dir)
        self.window.streaming_page.container_combo.setCurrentText(self.config.streaming.recording_container)
        self.window.streaming_page.quality_spin.setValue(self.config.streaming.jpeg_quality)

        # Start core services
        self.audio_mixer.start()
        if self.config.streaming.auto_start_obs_server:
            self.obs_server.start()
        if self.config.receiver.auto_start_discovery:
            self.toggle_receiver(force_start=True)

        self.run_diagnostics_async()
        self.rescan_devices_async()

        # Periodic UI refresh (video frames @ ~30ms, telemetry/meters @ 100ms)
        self._video_timer = QTimer(self)
        self._video_timer.timeout.connect(self._tick_video)
        self._video_timer.start(16)

        self._ui_timer = QTimer(self)
        self._ui_timer.timeout.connect(self._tick_telemetry)
        self._ui_timer.start(100)

        self.qt_app.aboutToQuit.connect(self.shutdown)

    def _on_log_entry(self, entry: LogEntry) -> None:
        self._log_signal.emit(entry)

    def _connect_signals(self) -> None:
        w = self.window
        w.dashboard_page.toggle_receiver_clicked.connect(self.toggle_receiver)
        w.dashboard_page.rescan_usb_clicked.connect(self.rescan_devices_async)
        w.mirroring_page.toggle_receiver_clicked.connect(self.toggle_receiver)
        w.mirroring_page.scaling_changed.connect(self._on_scaling_changed)
        w.mirroring_page.toggle_capture_clicked.connect(self._on_capture_toggled)

        am = w.audio_mixer_page
        am.channel_volume_changed.connect(self._on_ch_volume)
        am.channel_mute_toggled.connect(self._on_ch_mute)
        am.channel_sync_changed.connect(self._on_ch_sync)
        am.channel_capture_toggled.connect(self._on_ch_capture)
        am.master_volume_changed.connect(self.audio_mixer.set_master_volume)
        am.master_mute_toggled.connect(self.audio_mixer.set_master_muted)
        am.limiter_toggled.connect(lambda on: self.audio_mixer.set_limiter(on, self.config.audio.limiter_ceiling_db))
        am.echo_guard_toggled.connect(self.audio_mixer.set_echo_guard)
        am.monitor_toggled.connect(self._on_monitor_toggled)
        am.refresh_devices_clicked.connect(self.rescan_devices_async)

        sp = w.streaming_page
        sp.toggle_obs_server_clicked.connect(self.toggle_obs_server)
        sp.toggle_vcam_clicked.connect(self.toggle_vcam)
        sp.obs_quality_changed.connect(self._on_jpeg_quality)
        sp.recording_dir_changed.connect(self._on_rec_dir)

        w.devices_page.rescan_clicked.connect(self.rescan_devices_async)
        w.settings_page.save_clicked.connect(self._on_save_settings)
        w.settings_page.run_diagnostics_clicked.connect(self.run_diagnostics_async)

    def show(self) -> None:
        if self.config.general.start_minimized:
            self.window.showMinimized()
        else:
            self.window.show()

    def toggle_receiver(self, force_start: bool = False) -> None:
        cur = self.session_manager.snapshot()
        running = cur.state in ("listening", "connecting", "connected")
        if running and not force_start:
            self.window_capturer.stop()
            self.session_manager.stop()
            self.video_pipeline.clear()
        else:
            self.session_manager.config = self.config.receiver
            self.session_manager.max_width = self.config.video.max_width
            self.session_manager.max_height = self.config.video.max_height
            self.session_manager.max_fps = self.config.video.target_fps
            ok = self.session_manager.start()
            if (
                ok
                and self.session_manager.snapshot().active_backend == "uxplay"
                and self.config.receiver.capture_external_window
            ):
                self.window_capturer.window_title_hint = self.config.receiver.receiver_name
                self.window_capturer.start()

    def toggle_obs_server(self) -> None:
        if self.obs_server.running:
            self.obs_server.stop()
        else:
            self.obs_server.port = self.config.streaming.obs_port
            self.obs_server.start()

    def toggle_vcam(self) -> None:
        if self.vcam.status().active:
            self.vcam.stop()
        else:
            self.vcam.start()

    def _on_scaling_changed(self, mode: str) -> None:
        self.config.video.scaling_mode = mode
        self.window.mirroring_page.renderer.set_scaling_mode(mode)
        self.window.dashboard_page.video_preview.set_scaling_mode(mode)

    def _on_capture_toggled(self, enabled: bool) -> None:
        self.config.receiver.capture_external_window = enabled
        if enabled:
            self.window_capturer.start()
        else:
            self.window_capturer.stop()

    def _on_ch_volume(self, key: str, vol: float) -> None:
        self.audio_mixer.set_channel_volume(key, vol)
        if key in self.config.audio.channels:
            self.config.audio.channels[key].volume = vol

    def _on_ch_mute(self, key: str, muted: bool) -> None:
        self.audio_mixer.set_channel_muted(key, muted)
        if key in self.config.audio.channels:
            self.config.audio.channels[key].muted = muted

    def _on_ch_sync(self, key: str, offset_ms: float) -> None:
        self.audio_mixer.set_channel_sync_offset(key, offset_ms)
        if key in self.config.audio.channels:
            self.config.audio.channels[key].sync_offset_ms = offset_ms

    def _on_ch_capture(self, key: str, enable: bool, device_name: str) -> None:
        if enable:
            ok, msg = self.audio_mixer.start_channel_capture(key, device_name)
            if not ok:
                log.warning("Audio capture for '%s' failed: %s", key, msg)
                strip = self.window.audio_mixer_page.strips.get(key)
                if strip:
                    strip.cap_btn.blockSignals(True)
                    strip.cap_btn.setChecked(False)
                    strip.cap_btn.setText("Enable")
                    strip.cap_btn.blockSignals(False)
        else:
            self.audio_mixer.stop_channel_capture(key)

    def _on_monitor_toggled(self, enabled: bool, device_name: str) -> None:
        ok, msg = self.audio_mixer.set_monitor_output(enabled, device_name)
        if not ok:
            log.warning("Monitor output toggle failed: %s", msg)

    def _on_jpeg_quality(self, quality: int) -> None:
        self.config.streaming.jpeg_quality = quality
        self.video_pipeline.jpeg_quality = quality

    def _on_rec_dir(self, path: str) -> None:
        self.config.streaming.recording_dir = path
        self.config_manager.save()

    def _on_save_settings(self, cfg: AppConfig) -> None:
        self.config = cfg
        self.config_manager.config = cfg
        self.config_manager.save()
        log.info("Configuration saved to %s", self.config_manager.path)
        self.run_diagnostics_async()

    def run_diagnostics_async(self) -> None:
        def _worker():
            res = run_diagnostics(
                ffmpeg_override=self.config.video.ffmpeg_path,
                uxplay_override=self.config.receiver.uxplay_path,
            )
            self._diagnostics_ready.emit(res)

        threading.Thread(target=_worker, name="diag-worker", daemon=True).start()

    def rescan_devices_async(self) -> None:
        self._usb_summary = "Scanning USB, audio, and network devices…"
        self.window.devices_page.usb_note.setText(self._usb_summary)

        def _worker():
            usb_devs, usb_note = scan_apple_usb_devices()
            self.device_manager.refresh()
            au_devs = self.device_manager.all_devices()
            net_ifs = list_ipv4_interfaces()
            self._devices_ready.emit(usb_devs, usb_note, au_devs, net_ifs)

        threading.Thread(target=_worker, name="device-scan", daemon=True).start()

    def _apply_devices_scan(self, usb_devs, usb_note: str, au_devs, net_ifs) -> None:
        self._usb_devices = usb_devs
        self._usb_summary = usb_note
        log.info("Device scan complete: %s | %d audio | %d net", usb_note, len(au_devs), len(net_ifs))
        self.window.devices_page.update_devices(usb_devs, usb_note, au_devs, net_ifs)
        self.window.audio_mixer_page.populate_devices(
            self.device_manager, self.config.audio.channels
        )

    def _obs_status_extra(self) -> dict:
        rx = self.session_manager.snapshot()
        return {"receiver_state": rx.state, "receiver_detail": rx.detail}

    def _tick_video(self) -> None:
        seq, frame = self.video_pipeline.get_latest_frame(self._last_frame_seq)
        if frame is not None and seq != self._last_frame_seq:
            self._last_frame_seq = seq
            self.window.mirroring_page.renderer.update_frame(frame)
            self.window.dashboard_page.video_preview.update_frame(frame)
            if self.vcam.status().active:
                self.vcam.send_frame(frame)

    def _tick_telemetry(self) -> None:
        rx: ReceiverStatus = self.session_manager.snapshot()
        vm = self.video_pipeline.metrics()
        meters = self.audio_mixer.meter_snapshot()
        active_audio = sum(1 for st in meters.values() if st.active)

        badge_state = {
            "stopped": ("Stopped", "idle"),
            "listening": ("Waiting for iPhone", "listening"),
            "connecting": ("Connecting…", "warn"),
            "connected": ("Connected", "connected"),
            "error": ("Action Needed", "error"),
        }.get(rx.state, ("Unknown", "idle"))
        self.window.status_badge.set_state(badge_state[0], badge_state[1])
        self.window.header_obs_badge.set_state(
            "OBS Ready" if self.obs_server.running else "OBS Off",
            "connected" if self.obs_server.running else "idle",
        )

        self.window.dashboard_page.update_state(rx, vm, self._usb_summary, active_audio)
        self.window.mirroring_page.update_state(rx, vm)
        self.window.audio_mixer_page.update_meters(
            meters,
            self.audio_mixer.master_rms_db,
            self.audio_mixer.master_peak_db,
            self.audio_mixer.clipping_events,
            self.audio_mixer.echo_guard_note,
        )
        ao = inspect_audio_output(
            self.device_manager,
            ws_active=self.obs_server.ws_server.running,
            ws_audio_clients=self.obs_server.ws_server.client_count_for_path("/audio"),
        )
        self.window.streaming_page.update_state(
            running=self.obs_server.running,
            url=self.obs_server.url,
            video_clients=self.obs_server.video_clients,
            audio_clients=ao.obs_audio_clients,
            ws_port=self.obs_server.ws_server.port,
            vcam=self.vcam.status(),
            audio_out=ao,
        )

    def shutdown(self) -> None:
        log.info("Shutting down iMirror Studio...")
        self._video_timer.stop()
        self._ui_timer.stop()
        self.window_capturer.stop()
        self.session_manager.stop()
        self.video_pipeline.close()
        self.vcam.stop()
        self.obs_server.stop()
        self.audio_mixer.stop()
        self.config_manager.save()
        rh = get_ring_handler()
        if rh is not None:
            rh.remove_listener(self._on_log_entry)
