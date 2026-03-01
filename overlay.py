"""
overlay.py
----------
PySide6 frameless, always-on-top, transparent pill-shaped overlay window
anchored to the bottom-centre of the screen with a 20 px margin.

States
------
  RECORDING   – animated vertical bars reacting to live mic volume
  TRANSCRIBING – pulsing spinner + small "transcribing…" label
  DONE        – shows transcribed text for 2 s then fades out and hides

The overlay is completely hidden (hide()) when idle and never steals focus.
All public methods are safe to call from any thread via queued Qt signals.
"""

import math
from PySide6.QtCore import (
    QTimer, Qt, Signal, Slot, QPropertyAnimation, QEasingCurve, QRect,
)
from PySide6.QtGui import (
    QColor, QPainter, QPen, QBrush, QLinearGradient,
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
MARGIN_BOTTOM    = 52
RADIUS           = WIN_H // 2

# Glossy white-glass palette
GLASS_BG     = QColor(255, 255, 255, 175)   # white, ~69 % opaque
GLASS_BORDER = QColor(180, 195, 215, 150)   # soft grey-blue rim
GLASS_SHEEN  = QColor(255, 255, 255, 100)   # bright gloss highlight at top

# Blue accent for bars / spinner
ACCENT      = QColor(0x25, 0x63, 0xEB)   # #2563EB royal blue
ACCENT_DIM  = QColor(0x25, 0x63, 0xEB, 80)
TEXT_COLOR  = QColor(230, 230, 230)
LABEL_COLOR = QColor(100, 130, 180)

DONE_LINGER_MS   = 500    # brief pause before fade — no text shown
FADE_DURATION_MS = 350


class OverlayWindow(QWidget):
    """Borderless transparent pill overlay."""

    sig_set_state  = Signal(str)
    sig_set_volume = Signal(float)
    sig_set_text   = Signal(str)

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
        self._spinner_angle : float = 0.0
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

        self.sig_set_state .connect(self._on_set_state)
        self.sig_set_volume.connect(self._on_set_volume)
        self.sig_set_text  .connect(self._on_set_text)

        self._position_window()
        self.hide()

    # ── Public thread-safe API ─────────────────────────────────────────────

    def set_state(self, state: str) -> None:
        self.sig_set_state.emit(state)

    def set_volume(self, volume: float) -> None:
        self.sig_set_volume.emit(volume)

    def set_text(self, text: str) -> None:
        self.sig_set_text.emit(text)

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

    # ── Animation helpers ──────────────────────────────────────────────────

    def _tick(self) -> None:
        self._spinner_angle = (self._spinner_angle + 9) % 360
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
        x = screen.center().x() - WIN_W // 2
        y = screen.bottom() - WIN_H - MARGIN_BOTTOM
        self.move(x, y)

    # ── Painting ──────────────────────────────────────────────────────────

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        pill_rect = self.rect()

        pill_radius = WIN_H // 2

        self._draw_glass_pill(p, pill_rect, pill_radius)

        if self._state == "RECORDING":
            self._draw_recording(p, pill_rect)
        elif self._state == "TRANSCRIBING":
            self._draw_transcribing(p)

    def _draw_glass_pill(self, p: QPainter, pill_rect: QRect, radius: int) -> None:
        """Frosted-glass pill: dark base → top sheen gradient → white rim."""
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

        # 3. Thin white rim
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(GLASS_BORDER, 1.0))
        p.drawRoundedRect(
            pill_rect.adjusted(1, 1, -1, -1), radius - 1, radius - 1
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

    def _draw_transcribing(self, p: QPainter) -> None:
        """Centred spinner — pill is too narrow for a text label."""
        cy = WIN_H // 2
        cx = WIN_W // 2
        r  = 10

        pen = QPen(ACCENT, 2, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        start = int(self._spinner_angle) * 16
        span  = int(260 * 16 * (0.6 + 0.4 * math.sin(self._spinner_angle * 0.06)))
        p.drawArc(cx - r, cy - r, r * 2, r * 2, start, span)

