"""
overlay.py
----------
Transparent frameless overlay windows built on tkinter/Canvas.
No PySide6 dependency — tkinter ships with Python, zero added MB.

All public methods are called on the Tk main thread via main.py's
_schedule_ui() queue.  Do NOT call them directly from other threads.

Two classes
-----------
OverlayWindow  — Recording state pill: volume bars, transcribing pulse,
                 result text with fade-out.
NotifOverlay   — Toast pill for hotkey / action confirmations.
"""

import math
import time
import tkinter as tk
import tkinter.font as tkfont

# ── Chromakey colour (background that becomes transparent on Windows) ────────
_CHROMA = "#010101"

# ── Colour palette ────────────────────────────────────────────────────────────
_PILL_BG = "#14151E"    # pill fill
_PILL_RIM = "#252840"   # pill border — idle / done
_ACCENT  = "#2563EB"    # primary blue
_TEXT_HI = "#E8EDF5"    # primary text
_BAR_CLR = "#3B6EF0"    # volume bar

# ── Geometry ─────────────────────────────────────────────────────────────────
_W, _H  = 96, 44        # pill size
_R      = 22            # corner radius (= H/2 → full stadium shape)
_EDGE   = 52            # screen-edge margin (px)
_BARS   = 10            # number of volume bars
_BW     = 3             # bar width (px)
_BG_GAP = 2             # bar gap (px)
_BH_MAX = 22            # max bar height (px)
_BH_MIN = 4             # min bar height (px)


def _pill_pts(w: int, h: int, r: int) -> list:
    """Return a flat point list for a smooth rounded-rectangle polygon."""
    pts: list = []
    for cx, cy, a0, a1 in [
        (r,   r,   180, 270),
        (w-r, r,   270, 360),
        (w-r, h-r,   0,  90),
        (r,   h-r,  90, 180),
    ]:
        for deg in range(a0, a1, 6):
            rad = math.radians(deg)
            pts += [cx + r * math.cos(rad), cy + r * math.sin(rad)]
    return pts


def _has_font(name: str) -> bool:
    try:
        return name in tkfont.families()
    except Exception:
        return False


class OverlayWindow:
    """
    Transparent frameless recording overlay.

    States
    ------
    IDLE         — hidden
    RECORDING    — animated volume bars, blue rim
    TRANSCRIBING — pulsing dot + shifting border
    DONE         — result text, fades out after ~1.6 s
    """

    def __init__(self, root: tk.Tk) -> None:
        self._root    = root
        self._state   = "IDLE"
        self._volume  = 0.0
        self._text    = ""
        self._pos     = "bottom-center"
        self._opacity = 0.9
        self._anim_id = None
        self._auto_id = None

        # ── Window ───────────────────────────────────────────────────────
        w = tk.Toplevel(root)
        w.withdraw()
        w.overrideredirect(True)
        w.attributes("-topmost",          True)
        w.attributes("-transparentcolor", _CHROMA)
        w.attributes("-toolwindow",       True)
        w.config(bg=_CHROMA)
        w.resizable(False, False)
        self._win = w

        # ── Canvas ───────────────────────────────────────────────────────
        c = tk.Canvas(w, width=_W, height=_H,
                      bg=_CHROMA, highlightthickness=0, bd=0)
        c.pack()
        self._c = c

        # Pill background
        self._pill = c.create_polygon(
            *_pill_pts(_W, _H, _R),
            fill=_PILL_BG, outline=_PILL_RIM, width=1, smooth=True,
        )

        # Volume bars
        total_bw = _BARS * _BW + (_BARS - 1) * _BG_GAP
        ox = (_W - total_bw) // 2
        self._bars: list = []
        for i in range(_BARS):
            x  = ox + i * (_BW + _BG_GAP)
            cy = _H // 2
            self._bars.append(
                c.create_rectangle(
                    x, cy - _BH_MIN // 2,
                    x + _BW, cy + _BH_MIN // 2,
                    fill=_BAR_CLR, outline="", state="hidden",
                )
            )

        # Transcribing dot
        r = 5
        cx_dot, cy_dot = _W // 2, _H // 2
        self._dot = c.create_oval(
            cx_dot - r, cy_dot - r, cx_dot + r, cy_dot + r,
            fill=_ACCENT, outline="", state="hidden",
        )

        # Result text
        self._txt = c.create_text(
            _W // 2, _H // 2,
            text="", fill=_TEXT_HI,
            font=("Segoe UI", 8),
            state="hidden", width=_W - 14,
        )

    # ── Public API ────────────────────────────────────────────────────────────

    def set_state(self, state: str) -> None:
        self._cancel_timers()
        self._state = state

        if state == "IDLE":
            self._win.withdraw()
            return

        self._render(state)
        self._place()
        self._win.deiconify()
        self._win.attributes("-alpha", self._opacity)

        if state == "RECORDING":
            self._start_bar_anim()
        elif state == "TRANSCRIBING":
            self._start_pulse_anim()
        elif state == "DONE":
            self._auto_id = self._root.after(1600, self._fade_out)

    def set_volume(self, rms: float) -> None:
        self._volume = min(rms, 1.0)

    def set_text(self, text: str) -> None:
        self._text = text

    def set_position(self, pos: str) -> None:
        self._pos = pos
        if self._state != "IDLE":
            self._place()

    def set_opacity(self, opacity: float) -> None:
        self._opacity = max(0.1, min(1.0, opacity))
        if self._state != "IDLE":
            try:
                self._win.attributes("-alpha", self._opacity)
            except Exception:
                pass

    # ── Private ───────────────────────────────────────────────────────────────

    def _render(self, state: str) -> None:
        c = self._c
        if state == "RECORDING":
            c.itemconfig(self._pill, fill=_PILL_BG, outline=_ACCENT, width=1)
            for b in self._bars:
                c.itemconfig(b, state="normal")
            c.itemconfig(self._dot, state="hidden")
            c.itemconfig(self._txt, state="hidden")
        elif state == "TRANSCRIBING":
            c.itemconfig(self._pill, fill=_PILL_BG, outline=_ACCENT, width=2)
            for b in self._bars:
                c.itemconfig(b, state="hidden")
            c.itemconfig(self._dot, state="normal")
            c.itemconfig(self._txt, state="hidden")
        elif state == "DONE":
            c.itemconfig(self._pill, fill=_PILL_BG, outline=_PILL_RIM, width=1)
            for b in self._bars:
                c.itemconfig(b, state="hidden")
            c.itemconfig(self._dot, state="hidden")
            short = (self._text[:37] + "\u2026") if len(self._text) > 38 else self._text
            c.itemconfig(self._txt, text=short, state="normal")

    def _start_bar_anim(self) -> None:
        total_bw = _BARS * _BW + (_BARS - 1) * _BG_GAP
        ox = (_W - total_bw) // 2

        def _tick() -> None:
            if self._state != "RECORDING":
                return
            t = time.time()
            v = self._volume
            for i, bid in enumerate(self._bars):
                wave = 0.5 + 0.5 * math.sin(t * 7.5 + i * 0.65)
                h    = int(_BH_MIN + (_BH_MAX - _BH_MIN) * v * (0.25 + 0.75 * wave))
                h    = max(_BH_MIN, min(_BH_MAX, h))
                x    = ox + i * (_BW + _BG_GAP)
                cy   = _H // 2
                self._c.coords(bid, x, cy - h // 2, x + _BW, cy + h // 2)
            self._anim_id = self._root.after(33, _tick)

        _tick()

    def _start_pulse_anim(self) -> None:
        t0 = time.time()

        def _tick() -> None:
            if self._state != "TRANSCRIBING":
                return
            alpha = 0.5 + 0.5 * math.sin((time.time() - t0) * 3.5)
            r  = 4 + int(3 * alpha)
            cx, cy = _W // 2, _H // 2
            self._c.coords(self._dot, cx - r, cy - r, cx + r, cy + r)
            bv  = int(0x25 + 0x30 * alpha)
            col = f"#{bv:02x}63EB"
            self._c.itemconfig(self._pill, outline=col)
            self._anim_id = self._root.after(33, _tick)

        _tick()

    def _fade_out(self) -> None:
        alpha = [float(self._opacity)]

        def _step() -> None:
            alpha[0] = max(0.0, alpha[0] - 0.06)
            if alpha[0] == 0.0:
                self.set_state("IDLE")
                return
            try:
                self._win.attributes("-alpha", alpha[0])
            except Exception:
                return
            self._auto_id = self._root.after(28, _step)

        _step()

    def _cancel_timers(self) -> None:
        for attr in ("_anim_id", "_auto_id"):
            tid = getattr(self, attr, None)
            if tid:
                self._root.after_cancel(tid)
                setattr(self, attr, None)

    def _place(self) -> None:
        sw = self._win.winfo_screenwidth()
        sh = self._win.winfo_screenheight()
        m  = _EDGE
        coords = {
            "bottom-center": ((sw - _W) // 2, sh - _H - m),
            "bottom-right":  (sw - _W - m,    sh - _H - m),
            "bottom-left":   (m,               sh - _H - m),
            "top-center":    ((sw - _W) // 2,  m),
            "top-right":     (sw - _W - m,     m),
            "top-left":      (m,               m),
        }
        x, y = coords.get(self._pos, coords["bottom-center"])
        self._win.geometry(f"{_W}x{_H}+{x}+{y}")


class NotifOverlay:
    """
    Toast notification pill shown for ~2.4 s when a hotkey changes.
    Displays:  "  Label  ·  key  "
    """

    _MIN_W = 120
    _MAX_W = 320
    _NH    = 30

    def __init__(self, root: tk.Tk) -> None:
        self._root    = root
        self._pos     = "bottom-center"
        self._nw      = 200
        self._anim_id = None
        self._auto_id = None

        NH = self._NH
        w  = tk.Toplevel(root)
        w.withdraw()
        w.overrideredirect(True)
        w.attributes("-topmost",          True)
        w.attributes("-transparentcolor", _CHROMA)
        w.attributes("-toolwindow",       True)
        w.config(bg=_CHROMA)
        w.resizable(False, False)
        self._win = w

        c = tk.Canvas(w, width=self._nw, height=NH,
                      bg=_CHROMA, highlightthickness=0, bd=0)
        c.pack()
        self._c = c

        self._pill = c.create_polygon(
            *_pill_pts(self._nw, NH, NH // 2),
            fill="#1C1D2B", outline="#2D3158", width=1, smooth=True,
        )
        fam = "Cascadia Code" if _has_font("Cascadia Code") else "Consolas"
        self._txt = c.create_text(
            self._nw // 2, NH // 2,
            text="", fill=_TEXT_HI, font=(fam, 8),
        )

    # ── Public API ────────────────────────────────────────────────────────────

    def show_hotkey(self, label: str, key: str) -> None:
        text = f"  {label}  \u00b7  {key}  "
        NH   = self._NH
        self._c.itemconfig(self._txt, text=text)
        self._c.update_idletasks()

        bbox = self._c.bbox(self._txt)
        nw   = max(self._MIN_W, min(self._MAX_W,
               (bbox[2] - bbox[0] + 28) if bbox else self._nw))
        self._nw = nw

        self._c.config(width=nw)
        self._win.geometry(f"{nw}x{NH}")
        self._c.coords(self._txt, nw // 2, NH // 2)
        self._c.coords(self._pill, *_pill_pts(nw, NH, NH // 2))

        self._win.attributes("-alpha", 1.0)
        self._place()
        self._win.deiconify()

        for attr in ("_auto_id", "_anim_id"):
            tid = getattr(self, attr, None)
            if tid:
                self._root.after_cancel(tid)
                setattr(self, attr, None)

        self._auto_id = self._root.after(2400, self._fade_out)

    def set_position(self, pos: str) -> None:
        self._pos = pos

    # ── Private ───────────────────────────────────────────────────────────────

    def _fade_out(self) -> None:
        alpha = [1.0]

        def _step() -> None:
            alpha[0] = max(0.0, alpha[0] - 0.07)
            if alpha[0] == 0.0:
                self._win.withdraw()
                return
            try:
                self._win.attributes("-alpha", alpha[0])
            except Exception:
                return
            self._anim_id = self._root.after(28, _step)

        _step()

    def _place(self) -> None:
        sw = self._win.winfo_screenwidth()
        sh = self._win.winfo_screenheight()
        nw, NH = self._nw, self._NH
        m  = _EDGE
        coords = {
            "bottom-center": ((sw - nw) // 2, sh - m - _H - NH - 8),
            "bottom-right":  (sw - nw - m,    sh - m - _H - NH - 8),
            "bottom-left":   (m,               sh - m - _H - NH - 8),
            "top-center":    ((sw - nw) // 2,  m + _H + 8),
            "top-right":     (sw - nw - m,     m + _H + 8),
            "top-left":      (m,               m + _H + 8),
        }
        x, y = coords.get(self._pos, coords["bottom-center"])
        self._win.geometry(f"{nw}x{NH}+{x}+{y}")
