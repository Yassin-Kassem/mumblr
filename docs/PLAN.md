# Mumblr: Optimization + Standalone Packaging Plan

## Context
The app works correctly and needs two things: (1) optimized resource usage while maintaining accuracy, and (2) packaging into a standalone `.exe` that runs without a Python installation. The packaging requires specific code fixes to work correctly when frozen.

---

## Part 1: Source Code Optimizations

### 1. Fix `config_loader.py` for packaged app (CRITICAL correctness)
**File:** `config_loader.py:11`

`CONFIG_PATH` uses `__file__` which points inside PyInstaller's temp extraction folder when frozen — config changes never persist. Fix:
```python
import sys

def _get_config_dir() -> str:
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

CONFIG_PATH = os.path.join(_get_config_dir(), "config.json")
```

### 2. Lazy imports for `faster_whisper` in `transcriber.py` (Done)
**File:** `transcriber.py`

- `faster_whisper` and `ctranslate2` imported lazily inside `load()` — overlay appears immediately
- PyTorch fully removed — CUDA detection via ctranslate2, `torch.cuda.empty_cache()` wrapped in try/except
- NVIDIA DLL dirs registered via `_register_nvidia_dll_dirs()` at import time

### 3. Enable VAD filter in `config.json` (High impact: ~30% faster transcription on silent clips)
**File:** `config.json:7`

Change `"vad_filter": false` to `"vad_filter": true`. The DEFAULTS in `config_loader.py` already have `True` — this just syncs the on-disk config. The silence gate (RMS < 0.003) already prevents hallucinations independently, so VAD is additive protection, not the only guard.

### 4. Make `beam_size` configurable and reduce default (High impact: ~20% faster inference)
**Files:** `config_loader.py` (DEFAULTS), `config.json`, `transcriber.py:137`

- Add `"beam_size": 3` to DEFAULTS dict in `config_loader.py`
- Add `"beam_size": 3` to `config.json`
- In `transcriber.py.__init__`, add `self.beam_size: int = config.get("beam_size", 3)`
- Change `transcriber.py:137` from `beam_size=5` to `beam_size=self.beam_size`

Beam size 3 vs 5: ~20% faster inference, quality difference imperceptible for English conversational speech. Power users can set to 1 (max speed) or 5 (max quality) in config.json.

### 5. Remove unused dependencies (Done)
- PyTorch, scipy, torchvision, torchaudio, av, pygments all removed
- `nvidia-cudnn-cu12` uninstalled (ctranslate2 bundles its own cudnn)
- `nvidia-cublas-cu12` stripped to just `cublas64_12.dll`
- PySide6 stripped of WebEngine, 3D, QML, Designer (~535 MB freed)
- Automated via `scripts/strip_venv.py`

---

## Part 2: PyInstaller Packaging

### Prerequisites
```batch
venv\Scripts\activate
pip install pyinstaller
```

Optionally install UPX from https://upx.github.io/ (place `upx.exe` on PATH) for binary compression — but CUDA DLLs must be excluded from UPX (NVIDIA's driver reads internal metadata that UPX destroys).

### New file: `hook_torch_dlls.py` (runtime hook)
PyTorch uses non-standard DLL loading. This hook ensures Windows finds the DLLs after extraction:
```python
import os, sys
if getattr(sys, 'frozen', False):
    os.environ["PATH"] = sys._MEIPASS + os.pathsep + os.environ.get("PATH", "")
```

### New file: `mumblr.spec`
Key spec decisions:
- **`--onedir` mode** (not `--onefile`): PyTorch is too large to extract to temp on every run
- **`console=False`**: no console window
- **`datas`**: must collect `faster_whisper` assets (silero VAD ONNX model), ctranslate2 DLLs, onnxruntime DLLs, sounddevice PortAudio DLL, PySide6 platform plugins (`qwindows.dll` is mandatory)
- **`hiddenimports`**: pystray._win32, ctranslate2, faster_whisper submodules, onnxruntime.capi, huggingface_hub, torch internals
- **`excludes`**: scipy, torchaudio, torchvision, all unused PySide6 Qt modules (Qt3D, QtMultimedia, QtWebEngine, etc.)
- **`upx_exclude`**: all CUDA DLLs (`cublas64_*.dll`, `cudart64_*.dll`, `cudnn*.dll`, `torch_cuda.dll`, etc.), ctranslate2.dll, onnxruntime.dll

### Build
```batch
cd C:\Users\Yassin\Downloads\mumblr
venv\Scripts\activate
rmdir /s /q build dist
pyinstaller mumblr.spec
```
Output: `dist\Mumblr\Mumblr.exe` — zip the entire `dist\Mumblr\` folder to distribute.

### Expected bundle size
- With CUDA: ~400-500 MB (after running `scripts/strip_venv.py` — no torch, only cublas64_12.dll)
- CPU-only: ~300-400 MB — omit `nvidia-cublas-cu12` from requirements

### Whisper model is NOT bundled
Model weights (~800MB for large-v3-turbo) download to `%USERPROFILE%\.cache\huggingface\hub\` on first run. The tray amber icon indicates loading. Include a `README_FIRST.txt` in the dist folder warning about the first-run download.

---

## Part 3: Verification

### Before packaging (optimizations only)
```batch
venv\Scripts\activate && python main.py
```
- Overlay appears within 1-2 seconds (lazy import working)
- Tray shows amber immediately, green after model loads
- Push-to-talk transcribes and pastes correctly
- `config.json` created/updated in project directory

### After packaging
```batch
REM Basic launch
dist\Mumblr\Mumblr.exe

REM Verify config.json created next to .exe (not in temp)
dir dist\Mumblr\config.json

REM Copy to clean location (no Python), test from there
xcopy /E /I dist\Mumblr C:\Temp\MumblrTest\
C:\Temp\MumblrTest\Mumblr.exe
```

**Common failure modes:**
- `"Could not find Qt platform plugin qwindows"` → PySide6 platforms plugin dir missing from datas
- Crash on transcription → ctranslate2 or onnxruntime DLL not found; check `build\Mumblr\warn-Mumblr.txt`
- Config changes not persisting → `sys.frozen` path fix not applied correctly
- Model download fails silently → huggingface_hub hidden imports missing

### Check build warnings
```batch
type build\Mumblr\warn-Mumblr.txt | findstr /V "^#"
```
Any `missing module` for something the app uses = add to `hiddenimports`.
