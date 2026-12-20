"""Real Windows WASAPI input capture and native WASAPI loopback capture."""

from __future__ import annotations

import ctypes
import os
import threading
import time
import uuid
from ctypes import wintypes
from typing import Callable

import numpy as np

from app.logger import get_logger
from audio.synchronizer import resample_to_target

log = get_logger("audio.wasapi")


class WASAPIInputStream:
    """Captures microphone or line-in audio via PortAudio/WASAPI (sounddevice)."""

    def __init__(
        self,
        device_index: int | None,
        target_sample_rate: int = 48000,
        block_size: int = 480,
        on_audio: Callable[[np.ndarray], None] | None = None,
    ) -> None:
        self.device_index = device_index
        self.target_sample_rate = target_sample_rate
        self.block_size = block_size
        self._on_audio = on_audio
        self._stream = None
        self._running = False
        self.last_error = ""
        self.actual_samplerate = target_sample_rate

    @property
    def running(self) -> bool:
        return self._running

    def start(self) -> bool:
        if self._running:
            return True
        self.last_error = ""
        try:
            import sounddevice as sd

            if self.device_index is None:
                self.last_error = "No input device selected."
                return False
            dev = sd.query_devices(self.device_index)
            sr = int(dev.get("default_samplerate", self.target_sample_rate))
            ch = max(1, min(2, int(dev.get("max_input_channels", 1))))
            self.actual_samplerate = sr

            def _cb(indata, _frames, _time_info, status):
                if status:
                    log.debug("Input stream status: %s", status)
                if self._on_audio is None:
                    return
                block = np.asarray(indata, dtype=np.float32)
                if block.shape[1] == 1:
                    block = np.repeat(block, 2, axis=1)
                if sr != self.target_sample_rate:
                    block = resample_to_target(block, sr, self.target_sample_rate)
                self._on_audio(block)

            native_block = max(64, int(round(self.block_size * sr / self.target_sample_rate)))
            self._stream = sd.InputStream(
                device=self.device_index,
                channels=ch,
                samplerate=sr,
                blocksize=native_block,
                dtype="float32",
                latency="low",
                callback=_cb,
            )
            self._stream.start()
            self._running = True
            log.info("Started WASAPI input stream on device #%d (%s, %d Hz, %d ch)", self.device_index, dev.get("name"), sr, ch)
            return True
        except Exception as exc:
            self.last_error = str(exc)
            log.error("Failed to start WASAPI input stream: %s", exc)
            self._stream = None
            return False

    def stop(self) -> None:
        self._running = False
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None


# ---- Native Windows WASAPI Loopback (ole32.dll ctypes COM) ----

class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def from_str(cls, text: str) -> "_GUID":
        u = uuid.UUID(text)
        b = u.bytes_le
        g = cls()
        ctypes.memmove(ctypes.byref(g), b, 16)
        return g


class _WAVEFORMATEX(ctypes.Structure):
    _fields_ = [
        ("wFormatTag", wintypes.WORD),
        ("nChannels", wintypes.WORD),
        ("nSamplesPerSec", wintypes.DWORD),
        ("nAvgBytesPerSec", wintypes.DWORD),
        ("nBlockAlign", wintypes.WORD),
        ("wBitsPerSample", wintypes.WORD),
        ("cbSize", wintypes.WORD),
    ]


def _com_call(obj_ptr: ctypes.c_void_p, vtable_index: int, restype, argtypes, *args):
    vtable = ctypes.cast(obj_ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    fn_type = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
    fn = fn_type(vtable[vtable_index])
    return fn(obj_ptr, *args)


def _com_release(obj_ptr: ctypes.c_void_p | None) -> None:
    if obj_ptr and obj_ptr.value:
        try:
            _com_call(obj_ptr, 2, wintypes.ULONG, [])
        except Exception:
            pass


class WASAPILoopbackCapture:
    """Captures Windows desktop/system audio via native WASAPI loopback."""

    def __init__(
        self,
        target_sample_rate: int = 48000,
        on_audio: Callable[[np.ndarray], None] | None = None,
    ) -> None:
        self.target_sample_rate = target_sample_rate
        self._on_audio = on_audio
        self._running = False
        self._thread: threading.Thread | None = None
        self.last_error = ""
        self.actual_samplerate = target_sample_rate

    @property
    def running(self) -> bool:
        return self._running

    def start(self) -> bool:
        if self._running:
            return True
        if os.name != "nt":
            self.last_error = "WASAPI loopback is only available on Windows."
            return False
        self.last_error = ""
        self._running = True
        self._thread = threading.Thread(target=self._loop, name="wasapi-loopback", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None

    def _loop(self) -> None:
        ole32 = ctypes.windll.ole32
        ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
        ole32.CoInitializeEx.restype = ctypes.c_long
        ole32.CoInitializeEx(None, 0)  # COINIT_MULTITHREADED

        enumerator = ctypes.c_void_p()
        device = ctypes.c_void_p()
        audio_client = ctypes.c_void_p()
        capture_client = ctypes.c_void_p()
        pwfx = ctypes.POINTER(_WAVEFORMATEX)()

        try:
            clsid_enum = _GUID.from_str("BCDE0395-E52F-467C-8E3D-C4579291692E")
            iid_enum = _GUID.from_str("A95664D2-9614-4F35-A746-DE8DB63617E6")
            iid_client = _GUID.from_str("1CB9AD4C-DBFA-4C32-B178-C2F568A703B2")
            iid_capture = _GUID.from_str("C8ADBD64-E71E-48A0-A4DE-185C395CD317")

            ole32.CoCreateInstance.argtypes = [
                ctypes.POINTER(_GUID),
                ctypes.c_void_p,
                wintypes.DWORD,
                ctypes.POINTER(_GUID),
                ctypes.POINTER(ctypes.c_void_p),
            ]
            ole32.CoCreateInstance.restype = ctypes.c_long
            hr = ole32.CoCreateInstance(
                ctypes.byref(clsid_enum),
                None,
                23,  # CLSCTX_ALL
                ctypes.byref(iid_enum),
                ctypes.byref(enumerator),
            )
            if hr != 0:
                raise OSError(f"CoCreateInstance(MMDeviceEnumerator) failed: 0x{hr & 0xFFFFFFFF:08X}")

            # IMMDeviceEnumerator::GetDefaultAudioEndpoint (vtable 4)
            hr = _com_call(
                enumerator, 4, ctypes.c_long,
                [ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)],
                0, 0, ctypes.byref(device),  # eRender, eConsole
            )
            if hr != 0:
                raise OSError(f"GetDefaultAudioEndpoint failed: 0x{hr & 0xFFFFFFFF:08X}")

            # IMMDevice::Activate (vtable 3)
            hr = _com_call(
                device, 3, ctypes.c_long,
                [ctypes.POINTER(_GUID), wintypes.DWORD, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)],
                ctypes.byref(iid_client), 23, None, ctypes.byref(audio_client),
            )
            if hr != 0:
                raise OSError(f"IMMDevice::Activate(IAudioClient) failed: 0x{hr & 0xFFFFFFFF:08X}")

            # IAudioClient::GetMixFormat (vtable 8)
            hr = _com_call(
                audio_client, 8, ctypes.c_long,
                [ctypes.POINTER(ctypes.POINTER(_WAVEFORMATEX))],
                ctypes.byref(pwfx),
            )
            if hr != 0 or not pwfx:
                raise OSError(f"GetMixFormat failed: 0x{hr & 0xFFFFFFFF:08X}")

            wfx = pwfx.contents
            sr = int(wfx.nSamplesPerSec)
            ch = int(wfx.nChannels)
            bits = int(wfx.wBitsPerSample)
            fmt_tag = int(wfx.wFormatTag)
            self.actual_samplerate = sr

            # IAudioClient::Initialize (vtable 3) — shared mode, loopback flag
            AUDCLNT_SHAREMODE_SHARED = 0
            AUDCLNT_STREAMFLAGS_LOOPBACK = 0x00020000
            hns_buffer = 1000000  # 100 ms in 100-ns units
            hr = _com_call(
                audio_client, 3, ctypes.c_long,
                [ctypes.c_int, wintypes.DWORD, ctypes.c_int64, ctypes.c_int64, ctypes.c_void_p, ctypes.c_void_p],
                AUDCLNT_SHAREMODE_SHARED, AUDCLNT_STREAMFLAGS_LOOPBACK, hns_buffer, 0, pwfx, None,
            )
            if hr != 0:
                raise OSError(f"IAudioClient::Initialize(LOOPBACK) failed: 0x{hr & 0xFFFFFFFF:08X}")

            # IAudioClient::GetService (vtable 14)
            hr = _com_call(
                audio_client, 14, ctypes.c_long,
                [ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p)],
                ctypes.byref(iid_capture), ctypes.byref(capture_client),
            )
            if hr != 0:
                raise OSError(f"IAudioClient::GetService(IAudioCaptureClient) failed: 0x{hr & 0xFFFFFFFF:08X}")

            # IAudioClient::Start (vtable 10)
            hr = _com_call(audio_client, 10, ctypes.c_long, [])
            if hr != 0:
                raise OSError(f"IAudioClient::Start failed: 0x{hr & 0xFFFFFFFF:08X}")

            log.info("WASAPI loopback active (%d Hz, %d ch, %d-bit, tag=0x%X)", sr, ch, bits, fmt_tag)
            is_float = (bits == 32 and fmt_tag in (3, 0xFFFE))

            while self._running:
                packet_len = wintypes.UINT(0)
                hr = _com_call(
                    capture_client, 5, ctypes.c_long,  # GetNextPacketSize
                    [ctypes.POINTER(wintypes.UINT)],
                    ctypes.byref(packet_len),
                )
                if hr != 0:
                    break
                if packet_len.value == 0:
                    time.sleep(0.005)
                    continue

                while packet_len.value > 0 and self._running:
                    data_ptr = ctypes.c_void_p()
                    frames_read = wintypes.UINT(0)
                    flags = wintypes.DWORD(0)
                    hr = _com_call(
                        capture_client, 3, ctypes.c_long,  # GetBuffer
                        [
                            ctypes.POINTER(ctypes.c_void_p),
                            ctypes.POINTER(wintypes.UINT),
                            ctypes.POINTER(wintypes.DWORD),
                            ctypes.POINTER(ctypes.c_uint64),
                            ctypes.POINTER(ctypes.c_uint64),
                        ],
                        ctypes.byref(data_ptr),
                        ctypes.byref(frames_read),
                        ctypes.byref(flags),
                        None,
                        None,
                    )
                    if hr != 0:
                        break

                    n = int(frames_read.value)
                    if n > 0 and self._on_audio is not None:
                        if flags.value & 0x2:  # AUDCLNT_BUFFERFLAGS_SILENT
                            block = np.zeros((n, 2), dtype=np.float32)
                        elif data_ptr.value:
                            raw_bytes = ctypes.string_at(data_ptr.value, n * ch * (bits // 8))
                            if is_float:
                                arr = np.frombuffer(raw_bytes, dtype=np.float32).reshape((n, ch))
                            elif bits == 16:
                                arr = (np.frombuffer(raw_bytes, dtype=np.int16).astype(np.float32) / 32768.0).reshape((n, ch))
                            else:
                                arr = np.zeros((n, ch), dtype=np.float32)
                            if ch == 1:
                                block = np.repeat(arr, 2, axis=1)
                            else:
                                block = arr[:, :2].copy()
                        else:
                            block = np.zeros((n, 2), dtype=np.float32)

                        if sr != self.target_sample_rate and np.any(block):
                            block = resample_to_target(block, sr, self.target_sample_rate)
                        self._on_audio(block)

                    _com_call(capture_client, 4, ctypes.c_long, [wintypes.UINT], frames_read.value)  # ReleaseBuffer
                    _com_call(capture_client, 5, ctypes.c_long, [ctypes.POINTER(wintypes.UINT)], ctypes.byref(packet_len))

            _com_call(audio_client, 11, ctypes.c_long, [])  # Stop
        except Exception as exc:
            self.last_error = str(exc)
            log.warning("WASAPI loopback stopped: %s", exc)
        finally:
            if pwfx:
                try:
                    ole32.CoTaskMemFree(pwfx)
                except Exception:
                    pass
            _com_release(capture_client)
            _com_release(audio_client)
            _com_release(device)
            _com_release(enumerator)
            try:
                ole32.CoUninitialize()
            except Exception:
                pass
            self._running = False
