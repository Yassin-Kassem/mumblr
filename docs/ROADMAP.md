# Mumblr Roadmap

## Current State

Mumblr is a Windows desktop push-to-talk voice-to-text tool built with PySide6 and faster-whisper. It runs entirely locally — no cloud, no subscriptions, no data leaving the machine.

**Stack:** Python, PySide6 (Qt), faster-whisper, ctranslate2, sounddevice
**Current features:** Hold-to-talk transcription, system tray with model load/unload, auto-paste to focused window, overlay UI with volume visualization, hallucination filtering, silence gating, audio normalization.

---

## Phase 1: Reduce App Size — Complete

Venv reduced from 2,576 MB to 414 MB (84% reduction). GPU support fully preserved.

### What was done
- Removed PyTorch entirely (never needed — ctranslate2 has native CUDA)
- Uninstalled `nvidia-cudnn-cu12` (904 MB) — ctranslate2 bundles its own cudnn stub
- Stripped `nvidia-cublas-cu12` to just `cublas64_12.dll` (98 MB) — the only DLL loaded at runtime
- Stripped PySide6 of WebEngine, 3D, QML, Designer, etc. (535 MB freed, 85 MB remaining)
- Removed `av` (77 MB, replaced with stub), `pygments` (8 MB)
- Added CUDA DLL bootstrap in `transcriber.py` for Windows DLL search path
- Created `scripts/strip_venv.py` to automate all stripping

### Result
| Metric | Before | After |
|--------|--------|-------|
| Venv size | 2,576 MB | 414 MB |
| GPU support | Yes | Yes (via ctranslate2 + cublas64_12.dll) |
| Startup time | Baseline | ~2-4s faster (lazy imports) |
| Strip automation | Manual | `python scripts/strip_venv.py` |

---

## Phase 2: Settings GUI

Replace the manual `config.json` editing with a proper settings window.

### 2.1 Settings window (PySide6)
- Accessible from system tray right-click menu ("Settings...")
- Tabbed or single-page layout
- All changes persist to `config.json`

### 2.2 Configurable options
- **Hotkey picker** — click a field, press a key combo, it captures it
- **Model selector** — dropdown: tiny, base, small, medium, large-v3-turbo (with size labels)
- **Language selector** — dropdown of supported languages
- **Audio input device** — dropdown populated from sounddevice
- **Compute device** — CPU / CUDA toggle
- **Overlay position** — corner picker (top-left, top-right, bottom-left, bottom-right)
- **Overlay opacity** — slider
- **Auto-paste toggle** — checkbox
- **VAD filter toggle** — checkbox
- **Beam size** — slider (1-5)

### 2.3 Additional hotkeys
- Load/unload model hotkey
- Global enable/disable hotkey (suspend Mumblr without quitting)

---

## Phase 3: Core UX Improvements

Features that close the gap with commercial tools like Wispr Flow while keeping everything local.

### 3.1 Filler word removal (post-processing)
- Strip "um", "uh", "like", "you know", "I mean", "basically", "so", "right" when used as filler
- Auto-capitalize after sentence endings
- Clean up double spaces, trailing punctuation
- Implemented as a local rules engine (regex + heuristics), no LLM needed
- Togglable in settings

### 3.2 Streaming / real-time transcription
- Show words appearing in the overlay as the user speaks, instead of waiting for key release
- Use faster-whisper's chunked transcription support
- Significantly more responsive feel

### 3.3 Voice commands
- Recognize spoken keywords and convert to actions:
  - "new line" / "next line" -> `\n`
  - "new paragraph" -> `\n\n`
  - "period" / "full stop" -> `.`
  - "comma" -> `,`
  - "question mark" -> `?`
  - "exclamation mark" -> `!`
  - "undo that" -> remove last pasted text
  - "select all" -> Ctrl+A
- Togglable in settings, customizable command list

### 3.4 Custom vocabulary / personal dictionary
- User-defined word replacements (e.g., "Mumbler" -> "Mumblr", "jay son" -> "JSON")
- Editable list in settings GUI
- Applied as post-processing after transcription

---

## Phase 4: Power User Features

Features that differentiate Mumblr from competitors.

### 4.1 Transcription history
- Searchable log of all transcriptions with timestamps
- Shows which application the text was pasted into
- Accessible from tray menu or dedicated window
- Export to .txt / .csv
- Wispr Flow doesn't offer this

### 4.2 Per-app profiles
- Detect the focused application and auto-switch settings
- Example profiles:
  - Slack/Teams: casual, no auto-capitalize
  - VS Code: code-friendly vocabulary
  - Email: formal punctuation
  - Custom: user-defined per executable name

### 4.3 Translation mode
- Speak in language A, output text in language B
- faster-whisper already supports multilingual transcription
- Pair with a local translation model (CTranslate2-converted NLLB) for fully offline translation
- No competitor offers offline voice translation

### 4.4 Continuous dictation mode
- Toggle-on / toggle-off mode (not just push-to-talk)
- For long-form dictation: meeting notes, journal entries, brainstorming
- Auto-segments on pauses
- Works alongside push-to-talk (separate hotkey)

---

## Phase 5: Agentic Prompt Mode (Paid Feature)

The monetization angle. Users speak naturally, and Mumblr enhances their speech into well-structured prompts for AI tools (ChatGPT, Claude, Copilot, Cursor).

### 5.1 Concept
- Hold hotkey, ramble naturally: "uh make the button blue and move it to the right, also fix that bug where it crashes when you click submit twice"
- Mumblr outputs: "Change the submit button color to blue and align it to the right. Fix the double-click crash bug on the submit button."
- Ready to paste into any AI chat or IDE

### 5.2 Implementation
- **BYO API key model** — user provides their own OpenAI / Anthropic API key
- Zero server costs, no backend to maintain
- LLM post-processes the raw transcription into a clean, structured prompt
- Prompt templates: "bug report", "feature request", "code review", "general question", "explain this"

### 5.3 Monetization
- **Free tier:** raw transcription (everything in phases 1-4)
- **Paid tier:** one-time purchase or small subscription ($5-8/month)
  - Agentic prompt enhancement
  - Context-aware formatting
  - Prompt templates
  - Priority support
- BYO API key means the user pays their own LLM costs, Mumblr charges for the software only

### 5.4 Why this works
- Developers already pay for AI tools (Copilot, Cursor, JetBrains AI)
- Talking is 3-4x faster than typing prompts, but raw speech makes bad prompts
- No competitor does this specific thing
- The privacy angle: audio never leaves the machine (only the cleaned text hits the LLM API)

---

## Phase 6: Polish and Distribution

### 6.1 Open source the free tier
- Release on GitHub with a good README and demo GIF
- Free hosting via GitHub Releases for the installer
- Landing page on GitHub Pages (free)
- Post to r/speechrecognition, r/Python, r/Windows, Hacker News

### 6.2 Installer improvements
- Auto-updater (check GitHub Releases on launch)
- Start with Windows option (startup registry entry)
- First-run onboarding wizard (pick model size, test microphone, set hotkey)

### 6.3 Quality of life
- Multi-monitor overlay awareness (show on the monitor with the focused window)
- Audio recording export (save raw audio alongside transcript)
- Notification sounds (optional beep on record start/stop)
- Dark/light overlay theme

---

## Competitive Positioning

**Mumblr vs Wispr Flow:**

| | Mumblr | Wispr Flow |
|---|---|---|
| Privacy | 100% local, offline | Cloud-based |
| Price | Free (paid prompt mode) | $10/month |
| Platform | Windows | Mac, Windows, iOS |
| Transcription history | Yes | No |
| Offline translation | Yes (planned) | No |
| Agentic prompt mode | Yes (planned) | No |
| Custom vocabulary | Yes (planned) | Yes |
| Filler word removal | Planned (local) | Yes (cloud AI) |
| Streaming transcription | Planned | Yes |
| Open source | Yes | No |

**Pitch:** "Like Wispr Flow, but free, private, offline, with transcription history and AI prompt enhancement."
