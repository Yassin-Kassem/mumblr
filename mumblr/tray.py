"""
tray.py
-------
System tray icon and context menu powered by pystray + Pillow.

Model states
------------
  "loaded"   – model in VRAM, ready (green icon)
  "loading"  – model currently loading (amber icon, menu action disabled)
  "unloaded" – model freed from memory (grey icon)

Public API (all thread-safe):
  update_last_text(text: str)           – updates the "Last: …" menu entry
  update_model_state(loaded: bool)      – switch between loaded / unloaded
  update_model_loading()                – mark model as currently loading
"""

import threading
from PIL import Image, ImageDraw, ImageFont
import pystray
from pystray import MenuItem, Menu

ICON_SIZE = 64
_PAD = 10  # padding around circle


# ── Icon factory ──────────────────────────────────────────────────────────

def _circle_icon(fill_rgb: tuple, label: str = "") -> Image.Image:
    """Dark background with a filled circle and an optional single-char label."""
    img = Image.new("RGBA", (ICON_SIZE, ICON_SIZE), (18, 18, 20, 255))
    draw = ImageDraw.Draw(img)

    # Main circle
    draw.ellipse(
        [_PAD, _PAD, ICON_SIZE - _PAD, ICON_SIZE - _PAD],
        fill=fill_rgb + (255,),
    )

    # Small letter centred in the circle
    if label:
        r = (ICON_SIZE - 2 * _PAD) // 2
        cx = cy = ICON_SIZE // 2
        font_size = int(r * 0.85)
        try:
            font = ImageFont.truetype("arial.ttf", font_size)
        except OSError:
            font = ImageFont.load_default()
        bbox = draw.textbbox((0, 0), label, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.text(
            (cx - tw // 2, cy - th // 2 - bbox[1]),
            label,
            fill=(255, 255, 255, 220),
            font=font,
        )

    return img


# Pre-built icons
_ICON_LOADED   = _circle_icon((34, 197, 94),   "M")   # green  – ready
_ICON_LOADING  = _circle_icon((234, 179, 8),   "…")   # amber  – busy
_ICON_UNLOADED = _circle_icon((100, 100, 110), "M")   # grey   – off


class TrayIcon:
    """System tray wrapper with dynamic menu and icons."""

    def __init__(
        self,
        on_toggle_model: "callable",
        on_quit: "callable",
        on_settings: "callable | None" = None,
    ) -> None:
        self._on_toggle_model = on_toggle_model
        self._on_quit = on_quit
        self._on_settings = on_settings

        # "loaded" | "loading" | "unloaded"
        self._model_state: str = "loading"
        self._last_text: str = ""
        self._icon: pystray.Icon | None = None
        self._thread: threading.Thread | None = None

    # ── Public API ─────────────────────────────────────────────────────────

    def start(self) -> None:
        """Launch pystray in a daemon thread."""
        self._thread = threading.Thread(target=self._run, daemon=True, name="TrayThread")
        self._thread.start()

    def stop(self) -> None:
        if self._icon is not None:
            self._icon.stop()

    def update_last_text(self, text: str) -> None:
        truncated = text[:40] + "…" if len(text) > 40 else text
        self._last_text = truncated
        self._refresh()

    def update_model_state(self, loaded: bool) -> None:
        """Switch icon/menu between loaded and unloaded."""
        self._model_state = "loaded" if loaded else "unloaded"
        self._refresh()

    def update_model_loading(self) -> None:
        """Mark model as currently loading (disables the toggle action)."""
        self._model_state = "loading"
        self._refresh()

    # ── Private ────────────────────────────────────────────────────────────

    def _run(self) -> None:
        self._icon = pystray.Icon(
            "Mumblr",
            _ICON_LOADING,
            "Mumblr – loading model…",
            menu=self._build_menu(),
        )
        self._icon.run()

    def _current_icon(self) -> Image.Image:
        return {
            "loaded":   _ICON_LOADED,
            "loading":  _ICON_LOADING,
            "unloaded": _ICON_UNLOADED,
        }.get(self._model_state, _ICON_UNLOADED)

    def _current_tooltip(self) -> str:
        return {
            "loaded":   "Mumblr – model ready",
            "loading":  "Mumblr – loading model…",
            "unloaded": "Mumblr – model unloaded",
        }.get(self._model_state, "Mumblr")

    def _build_menu(self) -> Menu:
        state = self._model_state

        if state == "loaded":
            model_item = MenuItem(
                "  Unload Model",
                self._handle_toggle_model,
                enabled=True,
            )
            status_item = MenuItem("  ● Ready", None, enabled=False)
        elif state == "loading":
            model_item = MenuItem(
                "  Loading model…",
                None,
                enabled=False,
            )
            status_item = MenuItem("  ◌ Loading…", None, enabled=False)
        else:  # unloaded
            model_item = MenuItem(
                "  Load Model",
                self._handle_toggle_model,
                enabled=True,
            )
            status_item = MenuItem("  ○ Unloaded", None, enabled=False)

        last_label = (
            f"  Last: {self._last_text}" if self._last_text else "  Last: —"
        )

        settings_item = MenuItem(
            "  Settings…",
            self._handle_settings,
            enabled=self._on_settings is not None,
        )

        return Menu(
            status_item,
            model_item,
            MenuItem(last_label, None, enabled=False),
            Menu.SEPARATOR,
            settings_item,
            MenuItem("  Quit", self._handle_quit),
        )

    def _refresh(self) -> None:
        if self._icon is None:
            return
        try:
            self._icon.icon = self._current_icon()
            self._icon.title = self._current_tooltip()
            self._icon.menu = self._build_menu()
            self._icon.update_menu()
        except Exception:
            pass

    def _handle_toggle_model(self, icon, item) -> None:  # noqa: ANN001
        self._on_toggle_model()

    def _handle_settings(self, icon, item) -> None:  # noqa: ANN001
        if self._on_settings is not None:
            self._on_settings()

    def _handle_quit(self, icon, item) -> None:  # noqa: ANN001
        self._on_quit()
