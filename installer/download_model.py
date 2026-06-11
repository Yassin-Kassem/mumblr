"""
download_model.py
-----------------
Called by the Inno Setup installer to pre-fetch the Whisper model into
the HuggingFace cache (%USERPROFILE%\.cache\huggingface\hub\) before
Mumblr is launched for the first time.

Usage (from installer [Run] section):
    pythonw.exe download_model.py <model_size>

The model is downloaded to the standard HuggingFace cache directory,
which is the same location Mumblr reads from at runtime — no extra config needed.

We load on CPU/int8 just to trigger the download; the app will reload
on CUDA/float16 at runtime. The model weights file is shared between
both compute types so no duplicate download occurs.
"""

import sys
import os


def main():
    model_size = sys.argv[1] if len(sys.argv) > 1 else "medium"

    print(f"[download] Fetching Whisper model: {model_size}", flush=True)
    print(f"[download] Cache: {os.path.join(os.path.expanduser('~'), '.cache', 'huggingface', 'hub')}", flush=True)

    try:
        from faster_whisper import WhisperModel

        # Load on CPU/int8 — triggers the HuggingFace download without
        # requiring a GPU. The model binary is the same regardless of
        # compute type; only quantisation happens in memory at load time.
        print("[download] Downloading… this may take a few minutes.", flush=True)
        model = WhisperModel(model_size, device="cpu", compute_type="int8")
        del model
        print("[download] Model ready.", flush=True)

    except Exception as exc:
        # Don't fail the whole install if the download fails (e.g. no internet).
        # Mumblr will download on first launch instead.
        print(f"[download] Warning: could not pre-download model: {exc}", flush=True)
        print("[download] Mumblr will download the model on first launch.", flush=True)
        sys.exit(0)


if __name__ == "__main__":
    main()
