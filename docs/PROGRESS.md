# Mumblr — Progress Tracker

_Last updated: 2026-03-29_

---

## Phase 1: Reduce App Size (2.6 GB → 414 MB) — Complete

### 1.1 Remove PyTorch dependency
- [x] Lazy `import torch` inside `unload()` (no top-level import)
- [x] Replace `torch.cuda.is_available()` with ctranslate2's own CUDA detection
- [x] Make `torch.cuda.empty_cache()` optional (wrapped in try/except)
- [x] PyTorch fully removed — was never needed, ctranslate2 has native CUDA

### 1.2 NVIDIA CUDA package trimming
- [x] Uninstalled `nvidia-cudnn-cu12` (904 MB) — ctranslate2 bundles its own cudnn64_9.dll
- [x] Deleted `cublasLt64_12.dll` (638 MB) — not loaded by ctranslate2
- [x] Deleted `nvblas64_12.dll` (0.3 MB) — not loaded
- [x] Kept only `cublas64_12.dll` (98 MB) — the only DLL actually used

### 1.3 PySide6 trimming
- [x] Stripped WebEngine, 3D, QML, Designer, multimedia, translations (535 MB freed)
- [x] Kept only QtCore, QtGui, QtWidgets + platforms plugin (~85 MB)

### 1.4 Remove unused transitive dependencies
- [x] Removed `av` + `av.libs` (77 MB) — replaced with stub (Mumblr passes numpy arrays)
- [x] Removed `pygments` (8 MB) — never imported
- [x] Kept `onnxruntime` (39 MB) — needed for Silero VAD

### 1.5 CUDA DLL bootstrap
- [x] Added `_register_nvidia_dll_dirs()` in transcriber.py to register nvidia pip-package bin/ dirs with `os.add_dll_directory()` on Windows

### 1.6 Automation
- [x] Created `scripts/strip_venv.py` — idempotent script that automates all stripping

**Status:** Complete. Venv reduced from 2,576 MB to 414 MB (84% reduction).

---

## Phase 2: Settings GUI

### 2.1 Settings window
- [x] Dark-themed `SettingsDialog` (PySide6)
- [x] Accessible from system tray right-click menu ("Settings…")
- [x] Scrollable single-page layout

### 2.2 Configurable options
- [x] Hotkey picker (click-to-capture)
- [x] Model selector dropdown (tiny → large-v3-turbo, with size labels)
- [x] Language selector dropdown (29 languages + auto-detect)
- [x] Audio input device dropdown (populated from sounddevice)
- [x] Compute device toggle (CUDA / CPU)
- [x] Overlay position picker (3×2 visual grid)
- [x] Overlay opacity slider
- [x] Auto-paste toggle
- [x] VAD filter toggle
- [x] Beam size slider (1–5)

### 2.3 Additional hotkeys
- [x] Load/unload model hotkey
- [x] Global enable/disable hotkey

**Status:** Complete.

---

## Phase 3: Core UX Improvements

### 3.1 Filler word removal
- [ ] Strip filler words ("um", "uh", "like", "you know", "basically", etc.)
- [ ] Auto-capitalize after sentence endings
- [ ] Clean up double spaces and trailing punctuation
- [ ] Local rules engine (regex + heuristics, no LLM)
- [ ] Togglable in settings

### 3.2 Streaming / real-time transcription
- [ ] Show words in overlay as user speaks (don't wait for key release)
- [ ] Use faster-whisper chunked transcription
- [ ] Togglable in settings

### 3.3 Voice commands
- [ ] "new line" / "next line" → `\n`
- [ ] "new paragraph" → `\n\n`
- [ ] Punctuation commands ("period", "comma", "question mark", etc.)
- [ ] "undo that" → remove last pasted text
- [ ] "select all" → Ctrl+A
- [ ] Togglable in settings, customizable command list

### 3.4 Custom vocabulary / personal dictionary
- [ ] User-defined word replacements (e.g., "jay son" → "JSON")
- [ ] Editable list in settings GUI
- [ ] Applied as post-processing after transcription

**Status:** Not started.

---

## Phase 4: Power User Features

### 4.1 Transcription history
- [ ] Searchable log with timestamps
- [ ] Shows which app text was pasted into
- [ ] Accessible from tray menu
- [ ] Export to .txt / .csv

### 4.2 Per-app profiles
- [ ] Detect focused application
- [ ] Auto-switch settings per exe (Slack, VS Code, email, custom)

### 4.3 Translation mode
- [ ] Speak in language A, output in language B
- [ ] Local translation via CTranslate2-converted NLLB model
- [ ] Fully offline

### 4.4 Continuous dictation mode
- [ ] Toggle-on / toggle-off (not just push-to-talk)
- [ ] Auto-segments on pauses
- [ ] Separate hotkey from push-to-talk

**Status:** Not started.

---

## Phase 5: Agentic Prompt Mode (Paid Feature)

### 5.1 Core feature
- [ ] Raw transcription → clean structured AI prompt
- [ ] BYO API key (OpenAI / Anthropic)

### 5.2 Prompt templates
- [ ] "bug report", "feature request", "code review", "general question", "explain this"

### 5.3 Monetization
- [ ] Free tier: phases 1–4 (raw transcription)
- [ ] Paid tier: one-time or subscription ($5–8/month)
- [ ] License / activation mechanism

**Status:** Not started.

---

## Phase 6: Polish & Distribution

### 6.1 Open source
- [ ] GitHub release with README and demo GIF
- [ ] Landing page (GitHub Pages)
- [ ] Community posts (r/speechrecognition, r/Python, HN)

### 6.2 Installer improvements
- [ ] Auto-updater (check GitHub Releases on launch)
- [ ] Start with Windows option (startup registry entry)
- [ ] First-run onboarding wizard (model size, mic test, hotkey setup)

### 6.3 Quality of life
- [ ] Multi-monitor overlay awareness
- [ ] Audio recording export (save raw audio alongside transcript)
- [ ] Notification sounds (optional beep on record start/stop)
- [ ] Dark/light overlay theme

**Status:** Not started.

---

## Summary

| Phase | Description | Status |
|-------|-------------|--------|
| 1 | Reduce app size (2.6 GB → 414 MB) | Complete |
| 2 | Settings GUI | Complete |
| 3 | Core UX improvements | Not started |
| 4 | Power user features | Not started |
| 5 | Agentic prompt mode | Not started |
| 6 | Polish & distribution | Not started |
