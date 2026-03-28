MUMBLR — Push-to-Talk Speech-to-Text Overlay
=============================================

FIRST RUN — IMPORTANT
---------------------
On first launch, Mumblr will download the Whisper speech model (~800 MB).
This requires an internet connection and may take several minutes depending
on your connection speed.

The tray icon will show AMBER while the model is downloading and loading.
Once it turns GREEN, Mumblr is ready to use.

The model is saved to:
  %USERPROFILE%\.cache\huggingface\hub\
Subsequent launches load from cache instantly (no download needed).

USAGE
-----
- Hold RIGHT CTRL to record (tray icon turns RED)
- Release RIGHT CTRL to transcribe and auto-paste result
- Right-click the tray icon to exit

CONFIGURATION
-------------
Right-click the tray icon and select "Settings..." to open the settings GUI.
All settings are live — no restart needed.

Or edit config.json (in the same folder as Mumblr.exe) directly:
  hotkey          - key to hold for recording (default: "right ctrl")
  model_size      - whisper model (default: "medium")
  language        - language code (default: "en")
  device          - "cuda" for GPU, "cpu" for CPU-only
  compute_type    - "float16" (GPU) or "int8" (CPU)
  vad_filter      - true/false, filters silence (default: true)
  beam_size       - 1=fastest, 5=most accurate (default: 3)
  auto_paste      - automatically paste transcription (default: true)
  overlay_position - "bottom-center", "bottom-right", "bottom-left", etc.
  overlay_opacity  - 0.0 to 1.0 (default: 0.9)
  model_hotkey    - hotkey to load/unload model (free VRAM)
  enable_hotkey   - hotkey to pause/resume Mumblr

REQUIREMENTS
------------
- Windows 10/11 64-bit
- NVIDIA GPU recommended (CPU mode is slower but works)
- ~1 GB free disk space for model cache
- Internet connection for first run only
