"""
transcriber.py
--------------
Wraps the faster-whisper WhisperModel to provide load/unload/transcribe
operations. The model is kept permanently in VRAM for sub-second latency.
CPU fallback is automatic when CUDA is unavailable.
"""

import os
import sys
import threading
import numpy as np

# ── CUDA DLL bootstrap ───────────────────────────────────────────────────
# The pip nvidia-* packages install cuBLAS / cuDNN DLLs inside
# site-packages/nvidia/<lib>/bin/, which is NOT on the default Windows DLL
# search path.  We register those directories so ctranslate2 can find them.
def _register_nvidia_dll_dirs() -> None:
    """Add nvidia pip-package bin/ dirs to the DLL search path (Windows)."""
    if sys.platform != "win32":
        return
    try:
        import importlib.metadata
        nvidia_packages = [
            d.metadata["Name"]
            for d in importlib.metadata.distributions()
            if (d.metadata["Name"] or "").startswith("nvidia-")
        ]
    except Exception:
        return

    import site
    for sp in site.getsitepackages():
        for pkg_name in nvidia_packages:
            # nvidia-cublas-cu12 → nvidia/cublas
            short = pkg_name.replace("nvidia-", "").rsplit("-", 1)[0]
            bin_dir = os.path.join(sp, "nvidia", short, "bin")
            if os.path.isdir(bin_dir):
                os.add_dll_directory(bin_dir)
                os.environ["PATH"] = bin_dir + os.pathsep + os.environ.get("PATH", "")

_register_nvidia_dll_dirs()

SAMPLE_RATE = 16000

_CUDA_DLL_KEYWORDS = ("cublas", "cudnn", "cuda", "dll is not found", "cannot be loaded")

def _is_cuda_dll_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(kw in msg for kw in _CUDA_DLL_KEYWORDS)

# Whisper commonly hallucinates these phrases on near-silence or background noise.
_HALLUCINATIONS: frozenset[str] = frozenset({
    "thank you", "thank you.", "thanks", "thanks.", "thanks!",
    "thank you for watching", "thank you for watching.",
    "thank you for watching!", "thanks for watching.",
    "thanks for watching!", "you", "you.", ".", "..",
    "bye", "bye.", "bye!", "goodbye", "goodbye.",
    "please subscribe", "like and subscribe",
    "subtitles by", "subtitles by the amara.org community",
    "[ silence ]", "[silence]", "[ blank_audio ]", "[blank_audio]",
    "www.movieweb.com",
})


class Transcriber:
    """Thread-safe faster-whisper model wrapper."""

    def __init__(self, config: dict):
        self.model_size: str = config.get("model_size", "large-v3-turbo")
        self.language: str = config.get("language", "en")
        self.vad_filter: bool = config.get("vad_filter", True)
        self.beam_size: int = config.get("beam_size", 3)

        # Store requested device/compute — resolved in load() via ctranslate2
        self._requested_device: str = config.get("device", "cuda")
        self._requested_compute: str = config.get("compute_type", "float16")
        self.device: str = self._requested_device
        self.compute_type: str = self._requested_compute

        self._model = None
        self._lock = threading.Lock()
        self.is_loaded = False
        self.is_loading = False  # True while model.load() is in progress

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def load(self, on_status=None) -> None:
        """Load the Whisper model into VRAM / RAM. No-op if already loaded.

        on_status: optional callable(str) invoked with status strings during
                   loading so callers can update a progress UI.
        """
        with self._lock:
            if self._model is not None:
                return
            self.is_loading = True

        if on_status:
            on_status("Importing libraries…")

        # Lazy imports — defer until model load so the overlay appears
        # immediately on startup.
        import ctranslate2
        from faster_whisper import WhisperModel

        # Resolve device/compute using ctranslate2's own CUDA detection
        # (no torch dependency needed).
        if self._requested_device == "cuda" and ctranslate2.get_cuda_device_count() == 0:
            print("[Transcriber] CUDA unavailable — falling back to CPU/int8")
            self.device = "cpu"
            self.compute_type = "int8"
        else:
            self.device = self._requested_device
            self.compute_type = self._requested_compute

        if on_status:
            on_status("Loading model…")

        print(f"[Transcriber] Loading {self.model_size} on {self.device}/{self.compute_type} …")
        try:
            model = WhisperModel(
                self.model_size,
                device=self.device,
                compute_type=self.compute_type,
            )
        except Exception as exc:
            # cuBLAS / cuDNN DLLs missing even though a GPU was detected —
            # fall back to CPU if we haven't already.
            if self.device != "cpu" and _is_cuda_dll_error(exc):
                print(f"[Transcriber] CUDA DLL error on load, retrying on CPU/int8: {exc}")
                self.device = "cpu"
                self.compute_type = "int8"
                self._requested_device = "cpu"
                self._requested_compute = "int8"
                try:
                    model = WhisperModel(
                        self.model_size,
                        device=self.device,
                        compute_type=self.compute_type,
                    )
                except Exception as exc2:
                    print(f"[Transcriber] Model load failed (CPU fallback): {exc2}")
                    with self._lock:
                        self.is_loading = False
                    return
            else:
                print(f"[Transcriber] Model load failed: {exc}")
                with self._lock:
                    self.is_loading = False
                return

        with self._lock:
            self._model = model
            self.is_loaded = True
            self.is_loading = False
        print("[Transcriber] Model ready.")

    def unload(self) -> None:
        """Unload model and free VRAM."""
        with self._lock:
            if self._model is None:
                return
            del self._model
            self._model = None
            self.is_loaded = False
            try:
                import torch
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
            except ImportError:
                pass
            print("[Transcriber] Model unloaded and VRAM freed.")

    def transcribe(self, audio_np: np.ndarray) -> str:
        """
        Transcribe a 16 kHz mono float32 numpy array.
        Returns the transcribed string, or "" on failure/empty result.
        """
        # ── Audio diagnostics ─────────────────────────────────────────────
        duration = len(audio_np) / SAMPLE_RATE
        rms  = float(np.sqrt(np.mean(audio_np ** 2)))
        peak = float(np.max(np.abs(audio_np)))
        print(f"[transcribe] Audio: {duration:.2f}s  RMS={rms:.5f}  peak={peak:.5f}")

        # ── Silence gate ──────────────────────────────────────────────────
        # Skip transcription entirely on near-silent audio to prevent
        # Whisper hallucinations like "Thank you." on quiet input.
        if rms < 0.003:
            print("[transcribe] Audio is silence (RMS < 0.003) — skipping")
            return ""

        # Extra gate for very short, quiet clips.
        if duration < 0.5 and rms < 0.008:
            print("[transcribe] Short clip too quiet — skipping")
            return ""

        # ── Normalize audio ───────────────────────────────────────────────
        # Scale the signal so the loudest peak hits 0.95, which helps Whisper
        # enormously when the mic gain is low.
        if peak > 0.001:
            audio_np = audio_np * (0.95 / peak)
            print(f"[transcribe] Normalized: new peak=0.95 (gain={0.95/peak:.2f}x)")

        # ── Transcribe ────────────────────────────────────────────────────
        # faster-whisper accepts a float32 numpy array directly — no WAV needed.
        try:
            with self._lock:
                if self._model is None:
                    return ""
                segments, _info = self._model.transcribe(
                    audio_np,
                    language=self.language,
                    vad_filter=self.vad_filter,
                    beam_size=self.beam_size,
                )
                # Consume the generator while holding the lock.
                text = " ".join(seg.text.strip() for seg in segments).strip()

        except Exception as exc:
            print(f"[Transcriber] Transcription error: {exc}")
            # cuBLAS / cuDNN DLLs missing during inference — reload on CPU and retry once.
            if _is_cuda_dll_error(exc) and self.device != "cpu":
                print("[Transcriber] CUDA DLL error during transcription — reloading on CPU/int8 and retrying")
                # Update both the live and requested device so load() stays on CPU
                self.device = "cpu"
                self.compute_type = "int8"
                self._requested_device = "cpu"
                self._requested_compute = "int8"
                with self._lock:
                    self._model = None
                    self.is_loaded = False
                self.load()
                return self.transcribe(audio_np)
            return ""

        # ── Hallucination filter ──────────────────────────────────────────
        if text.lower() in _HALLUCINATIONS:
            print(f"[transcribe] Blocked hallucination: {repr(text)}")
            return ""

        return text
