"""
overlay.py
----------
PySide6 frameless, always-on-top, transparent pill-shaped overlay window.

States
------
  RECORDING    – animated vertical bars reacting to live mic volume
  TRANSCRIBING – breathing border pulse (width + alpha fade in/out)
  DONE         – shows transcribed text briefly then fades out and hides

The overlay is completely hidden (hide()) when idle and never steals focus.
All public methods are safe to call from any thread via queued Qt signals.
"""

import math
from PySide6.QtCore import (
    QTimer, Qt, Signal, Slot, QPropertyAnimation, QEasingCurve, QRect,
)
from PySide6.QtGui import (
    QColor, QFont, QPainter, QPen, QBrush, QLinearGradient, QFontMetrics,
)
from PySide6.QtWidgets import QWidget, QApplication


# ── Constants ──────────────────────────────────────────────────────────────
# Pill width sized to exactly contain the bars: 10*3 + 9*4 = 66px bars + 15px padding each side
BAR_COUNT        = 10
_BAR_W           = 3
_BAR_GAP         = 4
_BAR_TOTAL_W     = BAR_COUNT * _BAR_W + (BAR_COUNT - 1) * _BAR_GAP   # 66 px
_BAR_PAD_X       = 15                                                  # each side
WIN_W            = _BAR_TOTAL_W + 2 * _BAR_PAD_X                      # 96 px
WIN_H            = 44
MARGIN           = 52
RADIUS           = WIN_H // 2

# Glossy white-glass palette
GLASS_BG     = QColor(255, 255, 255, 175)   # white, ~69 % opaque
GLASS_BORDER = QColor(180, 195, 215, 150)   # soft grey-blue rim
GLASS_SHEEN  = QColor(255, 255, 255, 100)   # bright gloss highlight at top

# Blue accent for bars / border pulse
ACCENT      = QColor(0x25, 0x63, 0xEB)   # #2563EB royal blue
ACCENT_DIM  = QColor(0x25, 0x63, 0xEB, 80)
TEXT_COLOR  = QColor(230, 230, 230)
LABEL_COLOR = QColor(100, 130, 180)

DONE_LINGER_MS   = 500    # brief pause before fade — no text shown
FADE_DURATION_MS = 350


class OverlayWindow(QWidget):
    """Borderless transparent pill overlay."""

    sig_set_state    = Signal(str)
    sig_set_volume   = Signal(float)
    sig_set_text     = Signal(str)
    sig_set_position = Signal(str)

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowStaysOnTopHint
            | Qt.FramelessWindowHint
            | Qt.Tool
            | Qt.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedSize(WIN_W, WIN_H)

        self._state  = "IDLE"
        self._volume : float = 0.0
        self._text   : str   = ""
        self._pulse_angle : float = 0.0
        self._position_key : str  = "bottom-center"
        self._bar_phases: list[float] = [
            i * (2 * math.pi / BAR_COUNT) for i in range(BAR_COUNT)
        ]

        # ~30 fps repaint
        self._paint_timer = QTimer(self)
        self._paint_timer.setInterval(33)
        self._paint_timer.timeout.connect(self._tick)

        # DONE linger then fade
        self._done_timer = QTimer(self)
        self._done_timer.setSingleShot(True)
        self._done_timer.timeout.connect(self._start_fade_out)

        self._fade_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade_anim.setDuration(FADE_DURATION_MS)
        self._fade_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._fade_anim.finished.connect(self._on_fade_finished)

        self.sig_set_state   .connect(self._on_set_state)
        self.sig_set_volume  .connect(self._on_set_volume)
        self.sig_set_text    .connect(self._on_set_text)
        self.sig_set_position.connect(self._on_set_position)

        self._position_window()
        self.hide()

    # ── Public thread-safe API ─────────────────────────────────────────────

    def set_state(self, state: str) -> None:
        self.sig_set_state.emit(state)

    def set_volume(self, volume: float) -> None:
        self.sig_set_volume.emit(volume)

    def set_text(self, text: str) -> None:
        self.sig_set_text.emit(text)

    def set_position(self, position: str) -> None:
        self.sig_set_position.emit(position)

    # ── Slots ──────────────────────────────────────────────────────────────

    @Slot(str)
    def _on_set_state(self, state: str) -> None:
        self._state = state

        if state == "IDLE":
            self._paint_timer.stop()
            self._done_timer.stop()
            self.hide()
            return

        self._fade_anim.stop()
        self.setWindowOpacity(1.0)

        if not self.isVisible():
            self._position_window()
            self.show()

        if state in ("RECORDING", "TRANSCRIBING"):
            self._done_timer.stop()
            self._paint_timer.start()
        elif state == "DONE":
            self._paint_timer.start()
            self._done_timer.start(DONE_LINGER_MS)

    @Slot(float)
    def _on_set_volume(self, volume: float) -> None:
        self._volume = max(0.0, min(1.0, volume))

    @Slot(str)
    def _on_set_text(self, text: str) -> None:
        self._text = text

    @Slot(str)
    def _on_set_position(self, position: str) -> None:
        self._position_key = position
        self._position_window()

    # ── Animation helpers ──────────────────────────────────────────────────

    def _tick(self) -> None:
        self._pulse_angle = (self._pulse_angle + 6) % 360
        for i in range(BAR_COUNT):
            self._bar_phases[i] += 0.18
        self.update()

    def _start_fade_out(self) -> None:
        self._paint_timer.stop()
        self._fade_anim.setStartValue(1.0)
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.start()

    def _on_fade_finished(self) -> None:
        self.hide()
        self.setWindowOpacity(1.0)
        self._state = "IDLE"

    # ── Positioning ────────────────────────────────────────────────────────

    def _position_window(self) -> None:
        screen = QApplication.primaryScreen().availableGeometry()
        m = MARGIN

        positions = {
            "top-left":      (screen.left() + m,                    screen.top() + m),
            "top-center":    (screen.center().x() - WIN_W // 2,    screen.top() + m),
            "top-right":     (screen.right() - WIN_W - m,          screen.top() + m),
            "bottom-left":   (screen.left() + m,                    screen.bottom() - WIN_H - m),
            "bottom-center": (screen.center().x() - WIN_W // 2,    screen.bottom() - WIN_H - m),
            "bottom-right":  (screen.right() - WIN_W - m,          screen.bottom() - WIN_H - m),
        }

        x, y = positions.get(self._position_key, positions["bottom-center"])
        self.move(x, y)

    # ── Painting ──────────────────────────────────────────────────────────

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        rect   = self.rect()
        radius = WIN_H // 2

        if self._state == "TRANSCRIBING":
            # Breathing border: width and alpha pulse in/out
            phase = self._pulse_angle * math.pi / 180
            pulse = abs(math.sin(phase))
            bw    = 1.0 + 2.5 * pulse
            ba    = int(80 + 175 * pulse)
            bc    = QColor(ACCENT.red(), ACCENT.green(), ACCENT.blue(), ba)
            self._draw_glass_pill(p, rect, radius, border_width=bw, border_color=bc)
        else:
            self._draw_glass_pill(p, rect, radius)

        if self._state == "RECORDING":
            self._draw_recording(p, rect)

    def _draw_glass_pill(
        self,
        p: QPainter,
        pill_rect: QRect,
        radius: int,
        border_width: float = 1.0,
        border_color: QColor | None = None,
    ) -> None:
        """Frosted-glass pill: dark base -> top sheen gradient -> rim."""
        # 1. Dark semi-transparent base
        p.setBrush(QBrush(GLASS_BG))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(pill_rect, radius, radius)

        # 2. Top-half sheen (simulates glass reflection)
        sheen = QLinearGradient(0, pill_rect.top(), 0, pill_rect.top() + WIN_H // 2)
        sheen.setColorAt(0.0, GLASS_SHEEN)
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setBrush(QBrush(sheen))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(pill_rect, radius, radius)

        # 3. Border — animatable width and colour
        color  = border_color if border_color is not None else GLASS_BORDER
        inset  = max(1, int(border_width / 2) + 1)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(color, border_width))
        p.drawRoundedRect(
            pill_rect.adjusted(inset, inset, -inset, -inset),
            radius - inset,
            radius - inset,
        )

    def _draw_recording(self, p: QPainter, pill_rect: QRect) -> None:
        """Compact bar visualiser centred inside the pill."""
        pad_y = 8
        cy    = WIN_H // 2
        px    = pill_rect.x() + _BAR_PAD_X   # bars start exactly at left padding

        max_bar_h = WIN_H - pad_y * 2

        for i in range(BAR_COUNT):
            phase = self._bar_phases[i]
            wave  = 0.25 + 0.35 * math.sin(phase)
            h     = max(4, int((wave + self._volume * 0.65) * max_bar_h))
            h     = min(h, max_bar_h)

            x = px + i * (_BAR_W + _BAR_GAP)
            y = cy - h // 2

            alpha = int(140 + 115 * (wave + self._volume * 0.5))
            color = QColor(ACCENT)
            color.setAlpha(min(255, alpha))
            p.setBrush(QBrush(color))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(x, y, _BAR_W, h, 2, 2)


# ══════════════════════════════════════════════════════════════════════════
#  NotifOverlay — hotkey confirmation toast
# ══════════════════════════════════════════════════════════════════════════

_NOTIF_H       = WIN_H    # same height as main pill
_NOTIF_LINGER  = 2400     # ms before fade begins
_NOTIF_FADE    = 380      # ms for fade-out

# Dark text colours for the white-glass pill
_TXT_LABEL = QColor(28, 42, 62)      # dark navy for function name
_TXT_SEP   = QColor(138, 155, 175)   # muted blue-grey separator
_TXT_KEY   = QColor(22, 80, 190)     # blue for the key name (matches ACCENT)


class NotifOverlay(QWidget):
    """
    Frosted-glass pill toast shown when a hotkey is set in Settings.

    Renders: •  FunctionName  ·  key
    Same glass design as OverlayWindow.  Stacks above/below it, never overlaps.
    Thread-safe via Qt signals.
    """

    sig_show     = Signal(str, str)   # (function_label, key_name)
    sig_position = Signal(str)

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowStaysOnTopHint
            | Qt.FramelessWindowHint
            | Qt.Tool
            | Qt.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)

        self._label   : str   = ""
        self._key     : str   = ""
        self._pos_key : str   = "bottom-center"
        self._pill_w  : int   = 200    # recomputed on each show

        self._linger = QTimer(self)
        self._linger.setSingleShot(True)
        self._linger.timeout.connect(self._start_fade)

        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(_NOTIF_FADE)
        self._fade.setEasingCurve(QEasingCurve.OutCubic)
        self._fade.finished.connect(self._on_fade_done)

        self.sig_show.connect(self._on_show)
        self.sig_position.connect(self._on_position)

        self.hide()

    # ── Public thread-safe API ─────────────────────────────────────────────

    def show_hotkey(self, label: str, key: str) -> None:
        """Show a confirmation toast for a hotkey assignment."""
        self.sig_show.emit(label, key)

    def set_position(self, pos: str) -> None:
        self.sig_position.emit(pos)

    # ── Slots ──────────────────────────────────────────────────────────────

    @Slot(str)
    def _on_position(self, pos: str) -> None:
        self._pos_key = pos

    @Slot(str, str)
    def _on_show(self, label: str, key: str) -> None:
        self._label = label
        self._key   = key
        self._recompute_size()
        self._reposition()
        # Restart if already visible
        self._linger.stop()
        self._fade.stop()
        self.setWindowOpacity(1.0)
        self.show()
        self.raise_()
        self.update()
        self._linger.start(_NOTIF_LINGER)

    # ── Size / position ────────────────────────────────────────────────────

    def _recompute_size(self) -> None:
        fm_lbl = QFontMetrics(QFont("Segoe UI", 10))
        fm_key = QFontMetrics(QFont("Cascadia Code", 9))
        text_w = (
            fm_lbl.horizontalAdvance(self._label)
            + fm_lbl.horizontalAdvance("  \u00b7  ")   # middle dot separator
            + fm_key.horizontalAdvance(self._key)
        )
        # left radius (dot) + gap + text + right padding
        self._pill_w = max(180, _NOTIF_H + 4 + text_w + 20)
        self.setFixedSize(self._pill_w, _NOTIF_H)

    def _reposition(self) -> None:
        screen = QApplication.primaryScreen().availableGeometry()
        m   = MARGIN
        gap = WIN_H + 8   # offset from main overlay (stack above/below)
        hw  = self._pill_w // 2

        positions = {
            # top positions: notif appears BELOW the main overlay
            "top-left":      (screen.left() + m,               screen.top()    + m + gap),
            "top-center":    (screen.center().x() - hw,        screen.top()    + m + gap),
            "top-right":     (screen.right() - self._pill_w - m, screen.top() + m + gap),
            # bottom positions: notif appears ABOVE the main overlay
            "bottom-left":   (screen.left() + m,               screen.bottom() - WIN_H - m - gap),
            "bottom-center": (screen.center().x() - hw,        screen.bottom() - WIN_H - m - gap),
            "bottom-right":  (screen.right() - self._pill_w - m, screen.bottom() - WIN_H - m - gap),
        }
        x, y = positions.get(self._pos_key, positions["bottom-center"])
        self.move(x, y)

    # ── Fade ──────────────────────────────────────────────────────────────

    def _start_fade(self) -> None:
        self._fade.setStartValue(1.0)
        self._fade.setEndValue(0.0)
        self._fade.start()

    def _on_fade_done(self) -> None:
        self.hide()
        self.setWindowOpacity(1.0)

    # ── Paint ─────────────────────────────────────────────────────────────

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        r  = self.rect()
        hr = _NOTIF_H // 2   # corner radius = half-height → perfect pill

        # 1. Glass base
        p.setBrush(QBrush(GLASS_BG))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(r, hr, hr)

        # 2. Top-half sheen
        sheen = QLinearGradient(0, r.top(), 0, r.top() + hr)
        sheen.setColorAt(0.0, GLASS_SHEEN)
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setBrush(QBrush(sheen))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(r, hr, hr)

        # 3. Border
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(GLASS_BORDER, 1.0))
        p.drawRoundedRect(r.adjusted(1, 1, -1, -1), hr - 1, hr - 1)

        # 4. Blue accent dot — centred on the left lobe
        cy = _NOTIF_H // 2
        p.setBrush(QBrush(ACCENT))
        p.setPen(Qt.NoPen)
        p.drawEllipse(hr - 3, cy - 3, 6, 6)

        # 5. Text  ─ function label  ·  key
        tx       = hr + 9        # text starts after the dot
        baseline = cy + 5        # optical vertical centre

        # Function label
        lbl_font = QFont("Segoe UI", 10)
        p.setFont(lbl_font)
        p.setPen(QPen(_TXT_LABEL))
        p.drawText(tx, baseline, self._label)

        fm_lbl  = QFontMetrics(lbl_font)
        lbl_w   = fm_lbl.horizontalAdvance(self._label)
        sep     = "  \u00b7  "   # " · "

        # Separator
        p.setPen(QPen(_TXT_SEP))
        p.drawText(tx + lbl_w, baseline, sep)
        sep_w = fm_lbl.horizontalAdvance(sep)

        # Key name (monospace, blue)
        p.setFont(QFont("Cascadia Code", 9))
        p.setPen(QPen(_TXT_KEY))
        p.drawText(tx + lbl_w + sep_w, baseline, self._key)
