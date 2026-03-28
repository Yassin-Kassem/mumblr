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
  Main thread      : QApplication / overlay / settings dialog (Qt mandates this)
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
import signal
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
from PySide6.QtCore import QObject, Signal, QTimer
from PySide6.QtWidgets import QApplication

from mumblr.config_loader import load_config, save_config
from mumblr.overlay import OverlayWindow, NotifOverlay
from mumblr.recorder import Recorder
from mumblr.settings import SettingsDialog
from mumblr.transcriber import Transcriber
from mumblr.tray import TrayIcon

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


# ── Helper for cross-thread Qt signals ────────────────────────────────────

class _AppSignals(QObject):
    show_settings = Signal()


# ── Globals shared across threads ─────────────────────────────────────────
_app: QApplication | None = None
_signals: _AppSignals | None = None
_overlay: OverlayWindow | None = None
_recorder: Recorder | None = None
_transcriber: Transcriber | None = None
_tray: TrayIcon | None = None
_config: dict = {}
_settings_dialog: SettingsDialog | None = None
_notif_overlay: NotifOverlay | None = None

_is_recording = False
_record_lock = threading.Lock()
_focused_hwnd: int = 0   # HWND of the window focused when recording started
_mumblr_enabled: bool = True

# Key names the keyboard library reports — resolved at start-up.
_HOTKEY_NAME: str = "right ctrl"
_MODEL_HOTKEY: str = ""
_ENABLE_HOTKEY: str = ""


# ── Hotkey callbacks ───────────────────────────────────────────────────────

def _on_hotkey_press(event: keyboard.KeyboardEvent) -> None:
    """Called on any key press — filter to our hotkeys."""
    name = event.name

    # Additional hotkeys (always active, even when paused)
    if _MODEL_HOTKEY and name == _MODEL_HOTKEY:
        _on_toggle_model()
        return
    if _ENABLE_HOTKEY and name == _ENABLE_HOTKEY:
        _toggle_enabled()
        return

    # Main recording hotkey
    if name != _HOTKEY_NAME:
        return
    if not _mumblr_enabled:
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


# ── Enable / disable toggle ──────────────────────────────────────────────

def _toggle_enabled() -> None:
    """Toggle Mumblr on/off without quitting."""
    global _mumblr_enabled
    _mumblr_enabled = not _mumblr_enabled
    label = "Enabled" if _mumblr_enabled else "Paused"
    print(f"[main] Mumblr {label.lower()}")
    if _ENABLE_HOTKEY:
        _notif_overlay.show_hotkey(label, _ENABLE_HOTKEY)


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
    """Toggle model loaded/unloaded from tray menu or hotkey."""
    if _transcriber.is_loaded or _transcriber.is_loading:
        if _MODEL_HOTKEY:
            _notif_overlay.show_hotkey("Model Off", _MODEL_HOTKEY)
        threading.Thread(target=_do_unload_model, daemon=True).start()
    else:
        if _MODEL_HOTKEY:
            _notif_overlay.show_hotkey("Model On", _MODEL_HOTKEY)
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


# ── Settings ──────────────────────────────────────────────────────────────

def _on_settings_clicked() -> None:
    """Called from tray thread — emits signal to open settings on Qt thread."""
    _signals.show_settings.emit()


def _show_settings() -> None:
    """Open the settings dialog (runs on Qt main thread)."""
    global _settings_dialog

    if _settings_dialog is not None and _settings_dialog.isVisible():
        _settings_dialog.raise_()
        _settings_dialog.activateWindow()
        return

    _settings_dialog = SettingsDialog(_config)
    _settings_dialog.config_saved.connect(_apply_config)
    _settings_dialog.show()


def _apply_config(new_cfg: dict) -> None:
    """Apply a new config dict — called when the user clicks Save."""
    global _config, _HOTKEY_NAME, _MODEL_HOTKEY, _ENABLE_HOTKEY

    old = dict(_config)
    _config.update(new_cfg)
    save_config(new_cfg)
    print("[settings] Config saved and applied.")

    # ── Hotkey ────────────────────────────────────────────────────────────
    new_hk = new_cfg.get("hotkey", "right ctrl").lower().strip()
    if new_hk != _HOTKEY_NAME:
        _HOTKEY_NAME = new_hk
        print(f"[settings] Hotkey changed to '{_HOTKEY_NAME}'")

    # ── Additional hotkeys ────────────────────────────────────────────────
    _MODEL_HOTKEY = new_cfg.get("model_hotkey", "").lower().strip()
    _ENABLE_HOTKEY = new_cfg.get("enable_hotkey", "").lower().strip()

    # ── Hotkey notifications ───────────────────────────────────────────────
    # Collect the first changed, non-empty hotkey in priority order.
    # Deferred via singleShot(0) so the settings window finishes closing
    # before the pill tries to paint — avoids z-order and repaint races.
    _notif_target: tuple[str, str] | None = None
    for cfg_key, label in [
        ("hotkey",        "Record"),
        ("model_hotkey",  "Toggle Model"),
        ("enable_hotkey", "Enable / Disable"),
    ]:
        new_val = new_cfg.get(cfg_key, "").lower().strip()
        old_val = old.get(cfg_key, "").lower().strip()
        if new_val and new_val != old_val:
            _notif_target = (label, new_val)
            break

    if _notif_target is not None:
        _label, _key = _notif_target
        QTimer.singleShot(0, lambda: _notif_overlay.show_hotkey(_label, _key))

    # ── Overlay ───────────────────────────────────────────────────────────
    new_pos = new_cfg.get("overlay_position", "bottom-center")
    if new_pos != old.get("overlay_position"):
        _overlay.set_position(new_pos)
        _notif_overlay.set_position(new_pos)

    # ── Transcriber live settings ─────────────────────────────────────────
    _transcriber.language = new_cfg.get("language", "en")
    _transcriber.vad_filter = new_cfg.get("vad_filter", True)
    _transcriber.beam_size = new_cfg.get("beam_size", 3)

    # ── Recorder device ───────────────────────────────────────────────────
    new_dev = new_cfg.get("device_index", None)
    if new_dev != old.get("device_index"):
        _recorder._device_index = new_dev
        print(f"[settings] Audio device changed to {new_dev}")

    # ── Model reload needed? ──────────────────────────────────────────────
    model_keys = ("model_size", "device", "compute_type")
    if any(old.get(k) != new_cfg.get(k) for k in model_keys):
        print("[settings] Model settings changed — reloading model…")

        def _reload():
            _tray.update_model_loading()
            _transcriber.unload()
            _transcriber.model_size = new_cfg["model_size"]
            _transcriber._requested_device = new_cfg["device"]
            _transcriber._requested_compute = new_cfg["compute_type"]
            _transcriber.load()
            _tray.update_model_state(_transcriber.is_loaded)

        threading.Thread(target=_reload, daemon=True, name="ModelReload").start()


# ── Bootstrap ─────────────────────────────────────────────────────────────

def main() -> None:
    global _app, _signals, _overlay, _notif_overlay, _recorder, _transcriber, _tray, _config
    global _HOTKEY_NAME, _MODEL_HOTKEY, _ENABLE_HOTKEY

    # 1. Config
    _config = load_config()

    # 2. Qt application (must be on main thread)
    _app = QApplication(sys.argv)
    _app.setQuitOnLastWindowClosed(False)

    # 3. Cross-thread signal helper
    _signals = _AppSignals()
    _signals.show_settings.connect(_show_settings)

    # 4. Overlay
    _overlay = OverlayWindow()
    _overlay.set_position(_config.get("overlay_position", "bottom-center"))

    _notif_overlay = NotifOverlay()
    _notif_overlay.set_position(_config.get("overlay_position", "bottom-center"))

    # 5. Recorder (pass device_index from config if set)
    device_idx = _config.get("device_index", None)
    _recorder = Recorder(device_index=device_idx)

    # 6. Transcriber
    _transcriber = Transcriber(_config)

    # 7. Resolve hotkey names from config
    _HOTKEY_NAME = _config.get("hotkey", "right ctrl").lower().strip()
    _MODEL_HOTKEY = _config.get("model_hotkey", "").lower().strip()
    _ENABLE_HOTKEY = _config.get("enable_hotkey", "").lower().strip()

    # 8. Tray — starts in amber "loading" state; turns green when model is ready
    _tray = TrayIcon(
        on_toggle_model=_on_toggle_model,
        on_quit=_on_quit,
        on_settings=_on_settings_clicked,
    )
    _tray.start()

    # 9. Load model in background — tray icon shows amber while in progress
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

    # 12. Allow Ctrl+C in terminal to quit cleanly.
    #     QApplication.exec() blocks the Python GIL on Windows, so SIGINT is
    #     never delivered unless we force periodic Python wake-ups via a no-op
    #     timer.  The handler then schedules _on_quit on the Qt thread.
    signal.signal(signal.SIGINT, lambda *_: QTimer.singleShot(0, _on_quit))
    _sigint_wake = QTimer()
    _sigint_wake.setInterval(200)           # wake Python every 200 ms
    _sigint_wake.timeout.connect(lambda: None)
    _sigint_wake.start()

    print(f"[main] Mumblr running. Hold '{_HOTKEY_NAME}' to record.  Ctrl+C to quit.")
    sys.exit(_app.exec())


if __name__ == "__main__":
    main()
