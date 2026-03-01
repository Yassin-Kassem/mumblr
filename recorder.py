"""
recorder.py
-----------
Manages the sounddevice InputStream for microphone capture.
Runs at 16 kHz mono with a 128-frame buffer for low-latency volume readings.
Audio chunks are accumulated in a list; on stop() they are concatenated into
a single numpy array — no file I/O occurs during recording.
Exposes `rms_volume` (float 0-1) for real-time overlay animation.
"""

import threading
import numpy as np
import sounddevice as sd

SAMPLE_RATE = 16_000  # Hz
CHANNELS = 1
DTYPE = "float32"
BLOCKSIZE = 1024  # frames per callback (~64ms at 16kHz, balances latency vs reliability)


class Recorder:
    """Captures microphone audio while recording is active."""

    def __init__(self, device_index: int | None = None) -> None:
        self._stream: sd.InputStream | None = None
        self._chunks: list[np.ndarray] = []
        self._lock = threading.Lock()
        self._recording = False
        self._chunk_count = 0
        self._device_index = device_index  # None = use system default

        # Live RMS value in [0, 1] read by the overlay at ~30 fps
        self.rms_volume: float = 0.0

        # List available audio devices so the user can spot wrong device
        print("[Recorder] Available audio input devices:")
        try:
            devs = sd.query_devices()
            default_in = sd.default.device[0]
            for i, d in enumerate(devs):
                if d['max_input_channels'] > 0:
                    marker = " <-- DEFAULT" if i == default_in else ""
                    sel    = " <-- SELECTED" if i == device_index else ""
                    print(f"  [{i}] {d['name']}{marker}{sel}")
        except Exception as e:
            print(f"  (could not list devices: {e})")

        if device_index is not None:
            print(f"[Recorder] Config overrides device to index {device_index}")
        else:
            print(f"[Recorder] Using system default device")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def start_recording(self) -> None:
        """Open the mic stream and begin accumulating audio."""
        if self._recording:
            return

        self._chunks = []
        self._chunk_count = 0
        self._recording = True

        try:
            # Log the device we're actually opening
            dev_idx = self._device_index if self._device_index is not None else sd.default.device[0]
            dev_info = sd.query_devices(dev_idx)
            print(f"[Recorder] Opening input device: [{dev_idx}] {dev_info['name']}")

            self._stream = sd.InputStream(
                samplerate=SAMPLE_RATE,
                channels=CHANNELS,
                dtype=DTYPE,
                blocksize=BLOCKSIZE,
                device=self._device_index,  # None = system default
                callback=self._audio_callback,
            )
            self._stream.start()
            print("[Recorder] Recording started.")
        except Exception as exc:
            print(f"[Recorder] Failed to open mic stream: {exc}")
            self._recording = False
            raise

    def stop_recording(self) -> np.ndarray:
        """
        Stop the mic stream and return all recorded audio as a 1-D float32 array.
        Returns an empty array if nothing was recorded.
        """
        if not self._recording:
            return np.array([], dtype=np.float32)

        self._recording = False
        self.rms_volume = 0.0

        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None
            print("[Recorder] Recording stopped.")

        with self._lock:
            if not self._chunks:
                return np.array([], dtype=np.float32)
            audio = np.concatenate(self._chunks, axis=0).flatten()
            self._chunks = []
            return audio

    # ------------------------------------------------------------------
    # Private
    # ------------------------------------------------------------------

    def _audio_callback(
        self,
        indata: np.ndarray,
        frames: int,
        time,  # noqa: ANN001
        status: sd.CallbackFlags,
    ) -> None:
        """Called by sounddevice on each audio block (runs in C thread)."""
        if status:
            print(f"[Recorder] Stream status: {status}")

        chunk = indata.copy()

        with self._lock:
            self._chunks.append(chunk)
            self._chunk_count += 1

        # Compute RMS for overlay volume meter
        rms = float(np.sqrt(np.mean(chunk ** 2)))
        self.rms_volume = min(rms * 10.0, 1.0)

        # Log every ~30 chunks (~1s) so we can see mic levels without flooding
        if self._chunk_count % 30 == 1:
            print(f"[Recorder] chunk#{self._chunk_count}  RMS={rms:.5f}  vol={self.rms_volume:.3f}")
