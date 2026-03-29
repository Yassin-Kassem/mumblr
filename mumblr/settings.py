"""
settings.py
-----------
Settings dialog built with CustomTkinter.
Dark-themed sidebar navigation, 5 pages, live config updates.
No PySide6 dependency.

Usage
-----
    dlg = SettingsDialog(tk_root, config_dict, on_save=callback)
    dlg.show()       # raises if already visible
    dlg.is_visible() # True while open
"""

import threading
import tkinter as tk

import customtkinter as ctk
import keyboard

# ── Theme ─────────────────────────────────────────────────────────────────────
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

_BG      = "#0C0D10"
_SIDEBAR = "#090A0D"
_SURFACE = "#111318"
_BORDER  = "#1E2130"
_ACCENT  = "#4A6CF7"
_ACCENT_H = "#5F7EFF"
_ACCENT_DIM = "#1E2860"
_TEXT    = "#E8EDF5"
_MUTED   = "#45526A"
_DANGER  = "#EF4444"

# ── Data tables ───────────────────────────────────────────────────────────────
_LANGUAGES = [
    ("Auto-detect", "auto"),
    ("English",     "en"),
    ("Spanish",     "es"),
    ("French",      "fr"),
    ("German",      "de"),
    ("Italian",     "it"),
    ("Portuguese",  "pt"),
    ("Dutch",       "nl"),
    ("Polish",      "pl"),
    ("Russian",     "ru"),
    ("Japanese",    "ja"),
    ("Korean",      "ko"),
    ("Chinese",     "zh"),
    ("Arabic",      "ar"),
    ("Turkish",     "tr"),
    ("Ukrainian",   "uk"),
    ("Vietnamese",  "vi"),
    ("Hindi",       "hi"),
]

_MODELS = [
    ("tiny          (~75 MB)",      "tiny"),
    ("base          (~145 MB)",     "base"),
    ("small         (~465 MB)",     "small"),
    ("medium        (~1.5 GB)",     "medium"),
    ("large-v3-turbo (~809 MB)",    "large-v3-turbo"),
]

_NAV = ["General", "Model", "Audio", "Overlay", "Hotkeys"]

_POSITIONS = [
    ["top-left",    "top-center",    "top-right"],
    ["bottom-left", "bottom-center", "bottom-right"],
]
_POS_LABEL = {
    "top-left": "↖", "top-center": "↑", "top-right": "↗",
    "bottom-left": "↙", "bottom-center": "↓", "bottom-right": "↘",
}


# ── Helper widgets ────────────────────────────────────────────────────────────

class _HotkeyButton(ctk.CTkButton):
    """Click to capture the next key press from the keyboard library."""

    def __init__(self, parent, value: str = "", on_change=None, **kw):
        self._value      = value
        self._on_change  = on_change
        self._hook       = None
        self._listening  = False
        super().__init__(
            parent,
            text=value or "— none —",
            fg_color=_SURFACE,
            hover_color=_ACCENT_DIM,
            text_color=_TEXT,
            border_color=_BORDER,
            border_width=1,
            corner_radius=6,
            font=ctk.CTkFont("Cascadia Code", 11),
            width=140, height=30,
            command=self._toggle_listen,
            **kw,
        )

    def get(self) -> str:
        return self._value

    def set(self, value: str) -> None:
        self._value = value
        self.configure(text=value or "— none —", fg_color=_SURFACE,
                       text_color=_TEXT)

    def _toggle_listen(self) -> None:
        if self._listening:
            self._stop_listen()
        else:
            self._start_listen()

    def _start_listen(self) -> None:
        self._listening = True
        self.configure(text="Press a key…", fg_color=_ACCENT,
                       text_color="#ffffff")
        self._hook = keyboard.hook(self._on_key, suppress=False)

    def _stop_listen(self) -> None:
        self._listening = False
        if self._hook:
            keyboard.unhook(self._hook)
            self._hook = None
        self.configure(fg_color=_SURFACE, text_color=_TEXT,
                       text=self._value or "— none —")

    def _on_key(self, event) -> None:
        if event.event_type != "down":
            return
        name = event.name
        # Ignore lone modifiers
        if name in ("shift", "ctrl", "alt", "windows", "caps lock"):
            return
        keyboard.unhook(self._hook)
        self._hook      = None
        self._listening = False
        self._value     = name
        # Schedule UI update on the main thread
        self.after(0, lambda: self.configure(
            text=name, fg_color=_SURFACE, text_color=_TEXT))
        if self._on_change:
            self.after(0, lambda: self._on_change(name))


class _PositionPicker(ctk.CTkFrame):
    """2×3 grid of arrow buttons for overlay position selection."""

    def __init__(self, parent, value: str = "bottom-center", on_change=None, **kw):
        super().__init__(parent, fg_color=_SURFACE, corner_radius=8, **kw)
        self._value     = value
        self._on_change = on_change
        self._btns: dict = {}

        for row, row_positions in enumerate(_POSITIONS):
            for col, pos in enumerate(row_positions):
                btn = ctk.CTkButton(
                    self,
                    text=_POS_LABEL[pos],
                    width=44, height=36,
                    fg_color=_ACCENT if pos == value else _BORDER,
                    hover_color=_ACCENT_H,
                    text_color=_TEXT,
                    corner_radius=6,
                    font=ctk.CTkFont("Segoe UI", 14),
                    command=lambda p=pos: self._select(p),
                )
                btn.grid(row=row, column=col, padx=4, pady=4)
                self._btns[pos] = btn

    def get(self) -> str:
        return self._value

    def set(self, value: str) -> None:
        self._select(value)

    def _select(self, pos: str) -> None:
        if pos in self._btns:
            for p, btn in self._btns.items():
                btn.configure(fg_color=_ACCENT if p == pos else _BORDER)
        self._value = pos
        if self._on_change:
            self._on_change(pos)


# ── Utility builders ──────────────────────────────────────────────────────────

def _section(parent, title: str) -> ctk.CTkLabel:
    lbl = ctk.CTkLabel(
        parent, text=title.upper(),
        font=ctk.CTkFont("Segoe UI", 9, "bold"),
        text_color=_MUTED, anchor="w",
    )
    lbl.pack(fill="x", pady=(14, 4))
    return lbl


def _card(parent) -> ctk.CTkFrame:
    f = ctk.CTkFrame(parent, fg_color=_SURFACE, corner_radius=8,
                     border_color=_BORDER, border_width=1)
    f.pack(fill="x", pady=(0, 2))
    return f


def _row(card) -> ctk.CTkFrame:
    r = ctk.CTkFrame(card, fg_color="transparent")
    r.pack(fill="x", padx=14, pady=8)
    return r


def _label(row, text: str, sub: str = "") -> None:
    f = ctk.CTkFrame(row, fg_color="transparent")
    f.pack(side="left", fill="x", expand=True)
    ctk.CTkLabel(f, text=text, font=ctk.CTkFont("Segoe UI", 12),
                 text_color=_TEXT, anchor="w").pack(anchor="w")
    if sub:
        ctk.CTkLabel(f, text=sub, font=ctk.CTkFont("Segoe UI", 10),
                     text_color=_MUTED, anchor="w").pack(anchor="w")


# ── Main dialog ───────────────────────────────────────────────────────────────

class SettingsDialog:
    """
    Dark-themed settings window.

    Parameters
    ----------
    root     : tk.Tk — the application root window
    config   : dict  — current config (will not be mutated)
    on_save  : callable(dict) — called with the new config when user clicks Save
    """

    WIDTH  = 720
    HEIGHT = 520

    def __init__(self, root: tk.Tk, config: dict, on_save=None) -> None:
        self._root    = root
        self._cfg     = dict(config)
        self._on_save = on_save
        self._win     = None

    # ── Public ────────────────────────────────────────────────────────────────

    def show(self) -> None:
        if self._win and self._win.winfo_exists():
            self._win.lift()
            self._win.focus_force()
            return
        self._build()

    def is_visible(self) -> bool:
        return bool(self._win and self._win.winfo_exists()
                    and self._win.winfo_viewable())

    def raise_(self) -> None:
        if self._win and self._win.winfo_exists():
            self._win.lift()

    # ── Build ─────────────────────────────────────────────────────────────────

    def _build(self) -> None:
        win = ctk.CTkToplevel(self._root)
        win.title("Mumblr — Settings")
        win.geometry(f"{self.WIDTH}x{self.HEIGHT}")
        win.resizable(False, False)
        win.configure(fg_color=_BG)
        win.protocol("WM_DELETE_WINDOW", self._close)
        # Prevent brief white flash on Windows
        win.attributes("-alpha", 0)
        win.after(80, lambda: win.attributes("-alpha", 1))
        self._win = win

        # ── Layout ────────────────────────────────────────────────────────
        sidebar = ctk.CTkFrame(win, width=175, fg_color=_SIDEBAR,
                               corner_radius=0)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        content = ctk.CTkFrame(win, fg_color=_BG, corner_radius=0)
        content.pack(side="left", fill="both", expand=True)

        self._content = content

        # ── Sidebar ───────────────────────────────────────────────────────
        # Logo
        logo_wrap = ctk.CTkFrame(sidebar, fg_color=_SIDEBAR, height=68)
        logo_wrap.pack(fill="x")
        logo_wrap.pack_propagate(False)
        ctk.CTkLabel(
            logo_wrap, text="mumblr",
            font=ctk.CTkFont("Segoe UI", 20, "bold"),
            text_color=_TEXT,
        ).place(relx=0.5, rely=0.5, anchor="center")

        # Separator
        ctk.CTkFrame(sidebar, height=1, fg_color=_BORDER).pack(fill="x",
                                                                 padx=10)

        nav_frame = ctk.CTkFrame(sidebar, fg_color=_SIDEBAR)
        nav_frame.pack(fill="both", expand=True, pady=8)

        self._nav_btns: dict = {}
        for name in _NAV:
            btn = ctk.CTkButton(
                nav_frame, text=name,
                anchor="w",
                fg_color="transparent",
                text_color=_MUTED,
                hover_color="#181922",
                font=ctk.CTkFont("Segoe UI", 12),
                corner_radius=6,
                height=34,
                command=lambda n=name: self._show_page(n),
            )
            btn.pack(fill="x", padx=8, pady=1)
            self._nav_btns[name] = btn

        ctk.CTkLabel(
            sidebar, text="v1.0",
            font=ctk.CTkFont("Segoe UI", 9),
            text_color=_MUTED,
        ).pack(pady=10)

        # ── Pages ─────────────────────────────────────────────────────────
        self._pages: dict = {}
        self._current_page: str = ""

        for name, builder in [
            ("General", self._page_general),
            ("Model",   self._page_model),
            ("Audio",   self._page_audio),
            ("Overlay", self._page_overlay),
            ("Hotkeys", self._page_hotkeys),
        ]:
            frame = ctk.CTkScrollableFrame(
                content, fg_color=_BG, corner_radius=0,
                scrollbar_button_color=_BORDER,
                scrollbar_button_hover_color=_MUTED,
            )
            builder(frame)
            self._pages[name] = frame

        # Save button strip
        save_bar = ctk.CTkFrame(content, fg_color=_SIDEBAR,
                                corner_radius=0, height=52)
        save_bar.pack(side="bottom", fill="x")
        save_bar.pack_propagate(False)
        ctk.CTkButton(
            save_bar, text="Save",
            fg_color=_ACCENT, hover_color=_ACCENT_H,
            text_color="#ffffff",
            font=ctk.CTkFont("Segoe UI", 12, "bold"),
            width=100, height=34, corner_radius=6,
            command=self._save,
        ).place(relx=1.0, rely=0.5, anchor="e", x=-16)

        self._show_page("General")

    # ── Page switching ────────────────────────────────────────────────────────

    def _show_page(self, name: str) -> None:
        if self._current_page:
            self._pages[self._current_page].pack_forget()
            self._nav_btns[self._current_page].configure(
                fg_color="transparent", text_color=_MUTED)
        self._current_page = name
        # leave 52px for save bar
        self._pages[name].pack(fill="both", expand=True,
                               padx=20, pady=(12, 52))
        self._nav_btns[name].configure(fg_color=_SURFACE, text_color=_TEXT)

    # ── Page builders ─────────────────────────────────────────────────────────

    def _page_general(self, p: ctk.CTkScrollableFrame) -> None:
        _section(p, "Recording")

        c = _card(p)
        r = _row(c)
        _label(r, "Hotkey", "Hold to record")
        self._hotkey_btn = _HotkeyButton(
            r, value=self._cfg.get("hotkey", "right ctrl"),
            on_change=lambda v: self._set("hotkey", v),
        )
        self._hotkey_btn.pack(side="right")

        _section(p, "Behaviour")

        c = _card(p)
        r = _row(c)
        _label(r, "Auto-paste", "Paste transcription automatically")
        var = tk.BooleanVar(value=self._cfg.get("auto_paste", True))
        var.trace_add("write", lambda *_: self._set("auto_paste", var.get()))
        ctk.CTkSwitch(r, text="", variable=var, onvalue=True, offvalue=False,
                      progress_color=_ACCENT, button_color=_TEXT,
                      width=46, height=24).pack(side="right")

    def _page_model(self, p: ctk.CTkScrollableFrame) -> None:
        _section(p, "Whisper Model")

        # Model size
        c = _card(p)
        r = _row(c)
        _label(r, "Model size",
               "Larger = more accurate, more RAM/VRAM")
        model_labels = [m[0] for m in _MODELS]
        model_values = [m[1] for m in _MODELS]
        cur_model    = self._cfg.get("model_size", "medium")
        cur_idx      = model_values.index(cur_model) if cur_model in model_values else 3
        var_model    = tk.StringVar(value=model_labels[cur_idx])

        def _on_model_change(label: str) -> None:
            idx   = model_labels.index(label)
            self._set("model_size", model_values[idx])

        ctk.CTkComboBox(
            r, values=model_labels, variable=var_model,
            command=_on_model_change,
            fg_color=_SURFACE, button_color=_ACCENT,
            button_hover_color=_ACCENT_H,
            border_color=_BORDER,
            dropdown_fg_color=_SURFACE, dropdown_hover_color=_BORDER,
            text_color=_TEXT, dropdown_text_color=_TEXT,
            font=ctk.CTkFont("Segoe UI", 11),
            width=210, state="readonly",
        ).pack(side="right")

        # Language
        c = _card(p)
        r = _row(c)
        _label(r, "Language", "Transcription language")
        lang_labels = [l[0] for l in _LANGUAGES]
        lang_values = [l[1] for l in _LANGUAGES]
        cur_lang    = self._cfg.get("language", "en")
        cur_li      = lang_values.index(cur_lang) if cur_lang in lang_values else 1
        var_lang    = tk.StringVar(value=lang_labels[cur_li])

        def _on_lang_change(label: str) -> None:
            idx = lang_labels.index(label)
            self._set("language", lang_values[idx])

        ctk.CTkComboBox(
            r, values=lang_labels, variable=var_lang,
            command=_on_lang_change,
            fg_color=_SURFACE, button_color=_ACCENT,
            button_hover_color=_ACCENT_H,
            border_color=_BORDER,
            dropdown_fg_color=_SURFACE, dropdown_hover_color=_BORDER,
            text_color=_TEXT, dropdown_text_color=_TEXT,
            font=ctk.CTkFont("Segoe UI", 11),
            width=160, state="readonly",
        ).pack(side="right")

        _section(p, "Compute")

        # Device
        c = _card(p)
        r = _row(c)
        _label(r, "Device", "GPU requires NVIDIA CUDA")
        cur_dev = self._cfg.get("device", "cuda")
        var_dev = tk.StringVar(value=cur_dev.upper())

        def _on_device(v: str) -> None:
            d = v.lower()
            self._set("device", d)
            self._set("compute_type", "float16" if d == "cuda" else "int8")

        ctk.CTkSegmentedButton(
            r, values=["CUDA", "CPU"],
            variable=var_dev,
            command=_on_device,
            fg_color=_SURFACE,
            selected_color=_ACCENT,
            selected_hover_color=_ACCENT_H,
            unselected_color=_SURFACE,
            unselected_hover_color=_BORDER,
            text_color=_TEXT,
            font=ctk.CTkFont("Segoe UI", 11),
            width=120, height=30,
        ).pack(side="right")

        # Beam size
        c = _card(p)
        r = _row(c)
        _label(r, "Beam size", "1 = fastest · 5 = most accurate")
        beam_val = tk.IntVar(value=self._cfg.get("beam_size", 3))
        lbl_beam = ctk.CTkLabel(r, text=str(beam_val.get()),
                                font=ctk.CTkFont("Segoe UI", 11),
                                text_color=_TEXT, width=20)
        lbl_beam.pack(side="right", padx=(0, 8))

        def _on_beam(v) -> None:
            iv = int(round(float(v)))
            beam_val.set(iv)
            lbl_beam.configure(text=str(iv))
            self._set("beam_size", iv)

        ctk.CTkSlider(
            r, from_=1, to=5,
            variable=beam_val,
            command=_on_beam,
            number_of_steps=4,
            progress_color=_ACCENT,
            button_color=_ACCENT,
            button_hover_color=_ACCENT_H,
            fg_color=_BORDER,
            width=120, height=16,
        ).pack(side="right", padx=(0, 4))

    def _page_audio(self, p: ctk.CTkScrollableFrame) -> None:
        import sounddevice as sd

        _section(p, "Microphone")

        c = _card(p)
        r = _row(c)
        _label(r, "Input device")

        # Build device list
        devices = sd.query_devices()
        input_devs = [(i, d["name"]) for i, d in enumerate(devices)
                      if d["max_input_channels"] > 0]
        dev_names = ["System default"] + [d[1] for d in input_devs]
        dev_ids   = [None]             + [d[0] for d in input_devs]

        cur_idx_dev = self._cfg.get("device_index", None)
        cur_dev_sel = 0
        if cur_idx_dev is not None and cur_idx_dev in dev_ids:
            cur_dev_sel = dev_ids.index(cur_idx_dev)
        var_dev = tk.StringVar(value=dev_names[cur_dev_sel])

        def _on_dev(label: str) -> None:
            idx = dev_names.index(label)
            self._set("device_index", dev_ids[idx])

        ctk.CTkComboBox(
            r, values=dev_names, variable=var_dev,
            command=_on_dev,
            fg_color=_SURFACE, button_color=_ACCENT,
            button_hover_color=_ACCENT_H,
            border_color=_BORDER,
            dropdown_fg_color=_SURFACE, dropdown_hover_color=_BORDER,
            text_color=_TEXT, dropdown_text_color=_TEXT,
            font=ctk.CTkFont("Segoe UI", 11),
            width=200, state="readonly",
        ).pack(side="right")

        _section(p, "Filters")

        c = _card(p)
        r = _row(c)
        _label(r, "VAD filter",
               "Silero voice-activity detection (needs onnxruntime)")
        var_vad = tk.BooleanVar(value=self._cfg.get("vad_filter", True))
        var_vad.trace_add("write",
                          lambda *_: self._set("vad_filter", var_vad.get()))
        ctk.CTkSwitch(r, text="", variable=var_vad,
                      onvalue=True, offvalue=False,
                      progress_color=_ACCENT, button_color=_TEXT,
                      width=46, height=24).pack(side="right")

    def _page_overlay(self, p: ctk.CTkScrollableFrame) -> None:
        _section(p, "Position")

        c = _card(p)
        inner = ctk.CTkFrame(c, fg_color="transparent")
        inner.pack(padx=14, pady=10)
        _label(inner, "Screen position", "Where the pill appears")
        self._pos_picker = _PositionPicker(
            inner,
            value=self._cfg.get("overlay_position", "bottom-center"),
            on_change=lambda v: self._set("overlay_position", v),
        )
        self._pos_picker.pack(pady=(8, 0))

        _section(p, "Appearance")

        c = _card(p)
        r = _row(c)
        _label(r, "Opacity", "Pill transparency")
        cur_op  = int(self._cfg.get("overlay_opacity", 0.9) * 100)
        lbl_op  = ctk.CTkLabel(r, text=f"{cur_op}%",
                               font=ctk.CTkFont("Segoe UI", 11),
                               text_color=_TEXT, width=36)
        lbl_op.pack(side="right", padx=(0, 8))

        def _on_opacity(v) -> None:
            pct = int(round(float(v)))
            lbl_op.configure(text=f"{pct}%")
            self._set("overlay_opacity", pct / 100.0)

        ctk.CTkSlider(
            r, from_=30, to=100,
            command=_on_opacity,
            progress_color=_ACCENT,
            button_color=_ACCENT,
            button_hover_color=_ACCENT_H,
            fg_color=_BORDER,
            width=140, height=16,
        ).set(cur_op)

        # Inline slider pack after .set()
        for child in r.winfo_children():
            if isinstance(child, ctk.CTkSlider):
                child.pack(side="right", padx=(0, 4))
                break

    def _page_hotkeys(self, p: ctk.CTkScrollableFrame) -> None:
        _section(p, "Additional hotkeys")

        c = _card(p)
        r = _row(c)
        _label(r, "Toggle model",
               "Load / unload Whisper from VRAM")
        self._model_hk_btn = _HotkeyButton(
            r,
            value=self._cfg.get("model_hotkey", ""),
            on_change=lambda v: self._set("model_hotkey", v),
        )
        self._model_hk_btn.pack(side="right")

        c = _card(p)
        r = _row(c)
        _label(r, "Enable / Disable",
               "Pause Mumblr without quitting")
        self._enable_hk_btn = _HotkeyButton(
            r,
            value=self._cfg.get("enable_hotkey", ""),
            on_change=lambda v: self._set("enable_hotkey", v),
        )
        self._enable_hk_btn.pack(side="right")

        _section(p, "Clear")

        c = _card(p)
        r = _row(c)
        _label(r, "Clear hotkey", "Remove a configured hotkey")
        ctk.CTkButton(
            r, text="Clear model hotkey",
            fg_color=_SURFACE, hover_color=_DANGER,
            text_color=_MUTED, border_color=_BORDER, border_width=1,
            corner_radius=6, font=ctk.CTkFont("Segoe UI", 11),
            width=160, height=30,
            command=lambda: (self._set("model_hotkey", ""),
                             self._model_hk_btn.set("")),
        ).pack(side="right", padx=(0, 4))

    # ── Internals ─────────────────────────────────────────────────────────────

    def _set(self, key: str, value) -> None:
        self._cfg[key] = value

    def _save(self) -> None:
        if self._on_save:
            self._on_save(dict(self._cfg))
        self._close()

    def _close(self) -> None:
        # Unhook any active hotkey listeners
        for attr in ("_hotkey_btn", "_model_hk_btn", "_enable_hk_btn"):
            btn = getattr(self, attr, None)
            if btn and hasattr(btn, "_stop_listen"):
                try:
                    btn._stop_listen()
                except Exception:
                    pass
        if self._win and self._win.winfo_exists():
            self._win.destroy()
        self._win = None
