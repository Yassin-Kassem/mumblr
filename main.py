"""
main.py
-------
Entry point for Mumblr a Windows desktop voice-to-text tool.

Boot sequence
-------------
1. Load config (create config.json with defaults if missing).
2. Pre-load the Whisper model in a background thread.
3. Start the system tray (daemon thread).
4. Register the hotkey listener (keyboard library, background thread).
5. Run the QApplication event loop on the main thread.

Threading model
---------------
  Main thread      : QApplication / overlay (Qt mandates this)
  TrayThread       : pystray daemon
  HotkeyThread     : keyboard library (internal daemon)
  ModelLoadThread  : one-shot thread on startup
  TranscribeThread : one-shot thread per transcription job

No splash screen — the model is pre-downloaded by the installer.
Loading state is communicated via the tray icon (amber while loading, green when ready).
"""

import ctypes
import ctypes.wintypes
import os
import sys
import threading
import time

# When launched via pythonw.exe there is no console — redirect output to a
# log file so errors are not silently swallowed.
if sys.stdout is None or not hasattr(sys.stdout, 'write'):
    _log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mumblr.log")
    _log = open(_log_path, "w", encoding="utf-8", buffering=1)
    sys.stdout = _log
    sys.stderr = _log

import keyboard
import pyautogui
import pyperclip
from PySide6.QtWidgets import QApplication

from config_loader import load_config
from overlay import OverlayWindow
from recorder import Recorder
from transcriber import Transcriber
from tray import TrayIcon

# Win32 helpers for focus preservation
_user32   = ctypes.windll.user32
_kernel32 = ctypes.windll.kernel32


def _get_foreground_hwnd() -> int:
    """Return the HWND of the currently active window."""
    hwnd = _user32.GetForegroundWindow()
    # Also get the window title for diagnostics
    buf = ctypes.create_unicode_buffer(256)
    _user32.GetWindowTextW(hwnd, buf, 256)
    print(f"[focus] Saved HWND={hwnd}  title='{buf.value}'")
    return hwnd


def _force_foreground(hwnd: int) -> bool:
    """
    Forcibly bring hwnd to the foreground using AttachThreadInput.
    Plain SetForegroundWindow fails when our process isn't the foreground
    process (Windows foreground lock).  AttachThreadInput bypasses the lock
    by temporarily merging our input queue with the target thread's queue.
    """
    if not hwnd:
        print("[focus] No HWND saved — cannot restore focus")
        return False

    # Verify the window still exists
    if not _user32.IsWindow(hwnd):
        print(f"[focus] HWND={hwnd} no longer valid")
        return False

    cur_tid  = _kernel32.GetCurrentThreadId()
    tgt_tid  = _user32.GetWindowThreadProcessId(hwnd, None)

    attached = False
    if cur_tid != tgt_tid:
        attached = bool(_user32.AttachThreadInput(cur_tid, tgt_tid, True))
        print(f"[focus] AttachThreadInput cur={cur_tid} tgt={tgt_tid} ok={attached}")

    try:
        # Only restore if the window is actually minimized — otherwise
        # ShowWindow(SW_RESTORE) causes a visible minimize/restore flicker.
        if _user32.IsIconic(hwnd):
            print(f"[focus] Window is minimized, restoring")
            _user32.ShowWindow(hwnd, 9)  # SW_RESTORE

        ok = bool(_user32.SetForegroundWindow(hwnd))
        print(f"[focus] SetForegroundWindow({hwnd}) -> {ok}")
        return ok
    finally:
        if attached:
            _user32.AttachThreadInput(cur_tid, tgt_tid, False)


# ── Globals shared across threads ─────────────────────────────────────────
_app: QApplication | None = None
_overlay: OverlayWindow | None = None
_recorder: Recorder | None = None
_transcriber: Transcriber | None = None
_tray: TrayIcon | None = None
_config: dict = {}

_is_recording = False
_record_lock = threading.Lock()
_focused_hwnd: int = 0   # HWND of the window focused when recording started

# The exact key name the keyboard library will report — resolved at start-up.
_HOTKEY_NAME: str = "right ctrl"


# ── Hotkey callbacks ───────────────────────────────────────────────────────

def _on_hotkey_press(event: keyboard.KeyboardEvent) -> None:
    """Called on any key press — filter to our exact hotkey."""
    if event.name != _HOTKEY_NAME:
        return

    global _is_recording, _focused_hwnd

    with _record_lock:
        if _is_recording:
            print("[hotkey] Press ignored — already recording")
            return
        _is_recording = True

    print("[hotkey] Press detected — capturing foreground window")

    # Capture the currently focused window BEFORE the overlay shows.
    _focused_hwnd = _get_foreground_hwnd()

    # Model still loading?
    if _transcriber.is_loading:
        print("[hotkey] Model still loading, skipping")
        _overlay.set_text("Model still loading…")
        _overlay.set_state("DONE")
        _is_recording = False
        return

    # Model intentionally unloaded?
    if not _transcriber.is_loaded:
        print("[hotkey] Model not loaded, skipping")
        _overlay.set_text("Model unloaded.")
        _overlay.set_state("DONE")
        _is_recording = False
        return

    print("[hotkey] Starting recording…")
    _overlay.set_state("RECORDING")
    try:
        _recorder.start_recording()
    except Exception as exc:
        print(f"[hotkey] Recorder failed to start: {exc}")
        _overlay.set_state("IDLE")
        _is_recording = False


def _on_hotkey_release(event: keyboard.KeyboardEvent) -> None:
    """Called on any key release — filter to our exact hotkey."""
    if event.name != _HOTKEY_NAME:
        return

    global _is_recording

    with _record_lock:
        if not _is_recording:
            return
        _is_recording = False

    print("[hotkey] Released — stopping recorder")
    audio = _recorder.stop_recording()

    if audio is None or len(audio) == 0:
        print("[hotkey] No audio captured")
        _overlay.set_state("IDLE")
        return

    print(f"[hotkey] Captured {len(audio)/16000:.2f}s of audio — starting transcription thread")
    t = threading.Thread(
        target=_transcribe_and_paste,
        args=(audio,),
        daemon=True,
        name="TranscribeThread",
    )
    t.start()



def _transcribe_and_paste(audio_np) -> None:
    """Background thread: transcribe then paste/copy the result."""
    print("[transcribe] Starting transcription…")
    _overlay.set_state("TRANSCRIBING")

    text = _transcriber.transcribe(audio_np)
    print(f"[transcribe] Result: {repr(text)}")

    if not text:
        print("[transcribe] Empty result — hiding overlay")
        _overlay.set_state("IDLE")
        return

    # Update overlay and tray
    _overlay.set_text(text)
    _overlay.set_state("DONE")
    _tray.update_last_text(text)

    # ── Clipboard + paste ─────────────────────────────────────────────────
    auto_paste: bool = _config.get("auto_paste", True)
    try:
        pyperclip.copy(text)
        print(f"[paste] Clipboard set to: {repr(text[:60])}")

        if auto_paste:
            # Give the overlay time to render (so show() is processed)
            # before we try to steal focus back.
            time.sleep(0.15)

            ok = _force_foreground(_focused_hwnd)
            if not ok:
                print("[paste] SetForegroundWindow failed — attempting paste anyway")

            # Small extra settle time for the window to accept input
            time.sleep(0.1)

            # Use keyboard.send (raw SendInput) — more reliable than pyautogui
            # for paste across different apps / elevated windows.
            print("[paste] Sending Ctrl+V…")
            keyboard.send("ctrl+v")
            print("[paste] Done.")
        else:
            print("[paste] auto_paste=false — text in clipboard only")

    except Exception as exc:
        print(f"[paste] Error: {exc}")


# ── Volume polling ─────────────────────────────────────────────────────────

def _start_volume_poll() -> None:
    """Poll recorder.rms_volume and push it to the overlay at ~30 fps."""
    from PySide6.QtCore import QTimer

    timer = QTimer(_app)
    timer.setInterval(33)

    def _push_volume() -> None:
        if _is_recording and _recorder is not None:
            _overlay.set_volume(_recorder.rms_volume)

    timer.timeout.connect(_push_volume)
    timer.start()
    # Keep reference so timer is not GC'd
    _app._volume_timer = timer  # type: ignore[attr-defined]


# ── Tray callbacks ─────────────────────────────────────────────────────────

def _on_toggle_model() -> None:
    """Toggle model loaded/unloaded from tray menu."""
    if _transcriber.is_loaded or _transcriber.is_loading:
        threading.Thread(target=_do_unload_model, daemon=True).start()
    else:
        threading.Thread(target=_do_load_model, daemon=True).start()


def _do_unload_model() -> None:
    _transcriber.unload()
    _tray.update_model_state(False)


def _do_load_model() -> None:
    _tray.update_model_loading()      # amber icon while loading
    _transcriber.load()
    _tray.update_model_state(True)


def _on_quit() -> None:
    """Clean shutdown initiated from the tray."""
    print("[main] Quitting…")
    try:
        keyboard.unhook_all()
    except Exception:
        pass
    _tray.stop()
    if _app is not None:
        _app.quit()


# ── Bootstrap ─────────────────────────────────────────────────────────────

def main() -> None:
    global _app, _overlay, _recorder, _transcriber, _tray, _config, _HOTKEY_NAME

    # 1. Config
    _config = load_config()

    # 2. Qt application (must be on main thread)
    _app = QApplication(sys.argv)
    _app.setQuitOnLastWindowClosed(False)

    # 3. Overlay
    _overlay = OverlayWindow()

    # 4. Recorder (pass device_index from config if set)
    device_idx = _config.get("device_index", None)
    _recorder = Recorder(device_index=device_idx)

    # 5. Transcriber
    _transcriber = Transcriber(_config)

    # 6. Resolve the canonical key name from config so our filter matches
    #    what the keyboard library actually reports on this OS.
    _HOTKEY_NAME = _config.get("hotkey", "right ctrl").lower().strip()

    # 7. Tray — starts in amber "loading" state; turns green when model is ready
    _tray = TrayIcon(on_toggle_model=_on_toggle_model, on_quit=_on_quit)
    _tray.start()

    # 8. Load model in background — tray icon shows amber while in progress
    def _initial_load():
        _transcriber.load()
        _tray.update_model_state(_transcriber.is_loaded)

    threading.Thread(
        target=_initial_load,
        daemon=True,
        name="ModelLoadThread",
    ).start()

    # 10. Hotkey — hook ALL key events; filter by name inside the callback.
    #    This is the most reliable way to distinguish left vs right modifiers.
    try:
        keyboard.hook(lambda e: (
            _on_hotkey_press(e) if e.event_type == keyboard.KEY_DOWN
            else _on_hotkey_release(e) if e.event_type == keyboard.KEY_UP
            else None
        ))
    except Exception as exc:
        print(f"[main] Hotkey registration failed: {exc}")
        sys.exit(1)

    # 11. Volume poll timer
    _start_volume_poll()

    print(f"[main] Mumblr running. Hold '{_HOTKEY_NAME}' to record.")
    sys.exit(_app.exec())


if __name__ == "__main__":
    main()
