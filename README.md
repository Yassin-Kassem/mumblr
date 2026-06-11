<div align="center">

# Mumblr

**Local push-to-talk voice-to-text for Windows — no cloud, no subscription, no data leaving your machine.**

[![Python](https://img.shields.io/badge/python-3.10%2B-blue?logo=python&logoColor=white)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/platform-Windows-0078D6?logo=windows&logoColor=white)](https://github.com/Yassin-Kassem/mumblr)
[![License](https://img.shields.io/badge/license-MIT-22c55e)](LICENSE)
[![Model](https://img.shields.io/badge/model-faster--whisper-f97316)](https://github.com/SYSTRAN/faster-whisper)
[![GPU](https://img.shields.io/badge/GPU-CUDA%20supported-76b900?logo=nvidia&logoColor=white)](https://github.com/Yassin-Kassem/mumblr)

<!--
  Add a demo GIF here once captured:
  ![Mumblr demo](assets/demo.gif)
-->

</div>

---

Mumblr lives in your system tray. Hold a hotkey, speak, release — your words appear in whatever window you were typing in. Transcription runs on your machine using [faster-whisper](https://github.com/SYSTRAN/faster-whisper), a CTranslate2-optimised port of OpenAI Whisper. Nothing is sent anywhere.

## Features

- **Push-to-talk**: hold `Right Ctrl` (configurable), release to transcribe and paste
- **Auto-paste**: text lands directly in the focused window — no clipboard juggling
- **GPU-accelerated**: CUDA via ctranslate2 + cuBLAS; falls back to CPU automatically
- **Offline**: Whisper runs entirely on-device; no API key, no internet required
- **Hallucination filtering**: removes Whisper's common false-positive phrases on silence
- **VAD filter**: voice activity detection skips silent clips before inference (~30% speed-up)
- **Settings GUI**: dark-themed sidebar with hotkey picker, model selector, language selector, audio device picker, overlay controls, and more
- **System tray**: amber icon while the model loads, green when ready; right-click to open settings or quit
- **Transparent overlay**: pill-shaped recording indicator with live volume bars, transcribing pulse, and fade-out result text
- **13+ languages**: English, Spanish, French, German, Italian, Portuguese, Dutch, Polish, Russian, Japanese, Korean, Chinese, and auto-detect

## Installation

### Option A — Installer (recommended for end users)

Download `Mumblr_Setup.exe` from [Releases](https://github.com/Yassin-Kassem/mumblr/releases) and run it. The installer bundles everything except the Whisper model weights (~800 MB), which download to `%USERPROFILE%\.cache\huggingface\hub\` on first launch.

### Option B — From source

**Prerequisites:** Python 3.10+, Git, an NVIDIA GPU (optional but recommended)

```bat
git clone https://github.com/Yassin-Kassem/mumblr.git
cd mumblr
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

> **GPU note:** `nvidia-cublas-cu12` in `requirements.txt` installs the CUDA cuBLAS DLL. If you only have a CPU, remove that line before installing.

Launch:

```bat
python main.py
```

On first launch the tray icon turns amber while faster-whisper downloads and caches the model. It turns green when ready (~30–90 seconds depending on connection speed and model size).

## Usage

| Action | Default |
|--------|---------|
| Start recording | Hold `Right Ctrl` |
| Stop & transcribe | Release `Right Ctrl` |
| Load / unload model | `.` (period) |
| Open settings | Right-click tray icon → Settings |
| Quit | Right-click tray icon → Quit |

1. Keep Mumblr running in the background (tray icon = green).
2. Click into any text field (browser, IDE, chat app, terminal).
3. Hold the hotkey and speak naturally.
4. Release — transcribed text is pasted at the cursor.

## Configuration

Settings are stored in `config.json` next to `main.py`. All options are editable via the Settings GUI (tray icon → Settings).

| Key | Default | Description |
|-----|---------|-------------|
| `hotkey` | `right ctrl` | Push-to-talk key |
| `model_size` | `medium` | Whisper model: `tiny` / `base` / `small` / `medium` / `large-v3-turbo` |
| `device` | `cuda` | Compute device: `cuda` or `cpu` |
| `compute_type` | `float16` | Precision: `float16` (GPU) or `int8` (CPU) |
| `language` | `en` | Language code or `auto` for auto-detect |
| `auto_paste` | `true` | Auto-paste result into focused window |
| `vad_filter` | `true` | Skip non-speech audio before inference |
| `beam_size` | `3` | Beam search width (1 = fastest, 5 = most accurate) |
| `overlay_position` | `bottom-center` | Overlay anchor: `top-left`, `top-right`, `bottom-left`, `bottom-right`, `bottom-center` |
| `overlay_opacity` | `0.9` | Overlay transparency (0.0–1.0) |

## Architecture

```
main.py          Entry point — boot sequence, hotkey handler, tkinter event loop
mumblr/
  transcriber.py  Wraps faster-whisper; load/unload/transcribe; CUDA DLL bootstrap
  recorder.py     sounddevice capture; RMS silence gate; audio normalisation
  overlay.py      Transparent frameless tkinter pill — volume bars, pulse, result fade
  settings.py     CustomTkinter settings dialog — 5 pages, live config updates
  tray.py         pystray system tray icon; amber/green state; menu actions
  config_loader.py  config.json read/write with defaults
```

**Threading model:**

| Thread | Role |
|--------|------|
| Main (tkinter) | UI event loop, overlay, settings dialog |
| TrayThread | pystray daemon |
| HotkeyThread | keyboard library listener |
| ModelLoadThread | One-shot startup — loads Whisper model |
| TranscribeThread | One-shot per recording — runs inference |

Cross-thread UI calls are dispatched through a `SimpleQueue` drained by a recurring `root.after()` callback, keeping the tkinter event loop thread-safe.

## Tech Stack

| Library | Purpose |
|---------|---------|
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | Speech-to-text inference (CTranslate2 backend) |
| [sounddevice](https://python-sounddevice.readthedocs.io/) | Low-latency audio capture |
| [customtkinter](https://github.com/TomSchimansky/CustomTkinter) | Dark-themed settings UI |
| [pystray](https://github.com/moses-palmer/pystray) | System tray icon |
| [keyboard](https://github.com/boppreh/keyboard) | Global hotkey listener |
| [pyperclip](https://github.com/asweigart/pyperclip) | Clipboard fallback |
| [pyautogui](https://github.com/asweigart/pyautogui) | Simulated keypress paste |
| [nvidia-cublas-cu12](https://pypi.org/project/nvidia-cublas-cu12/) | CUDA cuBLAS for GPU inference |

## Roadmap

Planned features include filler-word removal, streaming real-time transcription, voice commands ("new line", "period"), custom vocabulary, transcription history, per-app profiles, offline translation mode, and an agentic prompt-enhancement mode for AI tools. See [`docs/ROADMAP.md`](docs/ROADMAP.md) for the full plan.

## Development

```bat
# Activate the venv
venv\Scripts\activate

# Run from source
python main.py

# Trim the venv (removes unused GPU DLLs and dev tools)
python scripts/strip_venv.py
```

Logs are written to `mumblr.log` in the project root when launched via `pythonw.exe` (no console).

## License

MIT — see [LICENSE](LICENSE).
