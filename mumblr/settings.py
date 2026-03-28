"""
settings.py
-----------
Settings window for Mumblr.
Sidebar navigation · per-section content panels · resizable normal window.
"""

import os

from PySide6.QtCore import (
    Qt, Signal, QTimer, Slot,
    QPropertyAnimation, QEasingCurve, QAbstractAnimation,
)
from PySide6.QtGui import QColor, QFont, QPainter, QPixmap, QCursor, QPalette
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QComboBox, QSlider, QScrollArea, QStackedWidget,
    QFrame, QSizePolicy, QGraphicsOpacityEffect, QApplication,
)

try:
    from PySide6.QtSvg import QSvgRenderer
    _HAS_SVG = True
except ImportError:
    _HAS_SVG = False

import keyboard
import sounddevice as sd


# ── Palette ───────────────────────────────────────────────────────────────
_BG       = "#0C0D10"      # main content bg
_SIDEBAR  = "#090A0D"      # sidebar bg
_SURFACE  = "#111318"      # group card surface
_ROW_HVR  = "#0F1318"      # row hover tint
_INPUT    = "#0A0C11"      # input fields
_SEP      = "#181C24"      # divider lines
_BORDER   = "#1D2230"      # card / input borders
_BORDER_I = "#252C3C"      # interactive border (hover)
_BORDER_F = "#4A6CF7"      # focused border
_ACCENT   = "#4A6CF7"      # indigo-blue accent
_ACCENT_H = "#3A5CE8"      # accent hover
_GREEN    = "#10B981"      # save / success
_GREEN_H  = "#0EA572"
_TEXT     = "#E8EDF5"      # primary text
_TEXT_DIM = "#8E9AB5"      # secondary text
_MUTED    = "#45526A"      # muted / placeholder
_LABEL    = "#6B7A99"      # setting row label
_NAV_ACT  = "#0F1723"      # active nav item bg
_PILL_OFF = "#0E1220"      # inactive device pill

# ── Data ──────────────────────────────────────────────────────────────────
LANGUAGES = [
    ("en", "English"),       ("zh", "Chinese"),      ("de", "German"),
    ("es", "Spanish"),       ("ru", "Russian"),       ("ko", "Korean"),
    ("fr", "French"),        ("ja", "Japanese"),      ("pt", "Portuguese"),
    ("tr", "Turkish"),       ("pl", "Polish"),        ("nl", "Dutch"),
    ("ar", "Arabic"),        ("sv", "Swedish"),       ("it", "Italian"),
    ("id", "Indonesian"),    ("hi", "Hindi"),         ("fi", "Finnish"),
    ("vi", "Vietnamese"),    ("uk", "Ukrainian"),     ("el", "Greek"),
    ("cs", "Czech"),         ("ro", "Romanian"),      ("da", "Danish"),
    ("hu", "Hungarian"),     ("no", "Norwegian"),     ("th", "Thai"),
    ("he", "Hebrew"),        ("auto", "Auto-detect"),
]
MODELS = [
    ("tiny",           "Tiny  \u00b7  ~75 MB"),
    ("base",           "Base  \u00b7  ~150 MB"),
    ("small",          "Small  \u00b7  ~500 MB"),
    ("medium",         "Medium  \u00b7  ~1.5 GB"),
    ("large-v3-turbo", "Large V3 Turbo  \u00b7  ~3 GB"),
]
NAV_ITEMS = [
    ("general", "General"),
    ("model",   "Model"),
    ("audio",   "Audio"),
    ("overlay", "Overlay"),
    ("hotkeys", "Hotkeys"),
]


# ── Global stylesheet ──────────────────────────────────────────────────────
_QSS = f"""
* {{ outline: none; }}

QMainWindow, QWidget#root {{
    background: {_BG};
}}
QLabel {{
    color: {_TEXT};
    background: transparent;
}}

/* ── Scrollbar ── */
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{
    background: transparent; width: 3px; margin: 0;
}}
QScrollBar::handle:vertical {{
    background: {_BORDER};
    border-radius: 2px;
    min-height: 24px;
}}
QScrollBar::add-line:vertical,
QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical,
QScrollBar::sub-page:vertical {{ background: none; }}

/* ── Combo ── */
QComboBox {{
    background: {_INPUT};
    color: {_TEXT};
    border: 1px solid {_BORDER};
    border-radius: 7px;
    padding: 0 12px;
    font-size: 13px;
    font-family: 'Segoe UI Variable Text', 'Segoe UI', sans-serif;
    min-height: 34px;
    selection-background-color: transparent;
}}
QComboBox:hover {{ border-color: {_BORDER_I}; }}
QComboBox:focus {{ border-color: {_ACCENT}; }}
QComboBox::drop-down {{ border: none; width: 28px; }}
QComboBox::down-arrow {{
    image: none;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 5px solid {_MUTED};
    margin-right: 10px;
}}
QComboBox QAbstractItemView {{
    background: #0E1118;
    color: {_TEXT};
    border: 1px solid {_BORDER};
    border-radius: 7px;
    selection-background-color: {_ACCENT};
    padding: 4px;
    outline: none;
}}

/* ── Slider ── */
QSlider::groove:horizontal {{
    background: {_BORDER};
    height: 2px;
    border-radius: 1px;
}}
QSlider::handle:horizontal {{
    background: {_ACCENT};
    width: 14px; height: 14px;
    margin: -6px 0;
    border-radius: 7px;
}}
QSlider::handle:horizontal:hover {{ background: {_ACCENT_H}; }}
QSlider::sub-page:horizontal {{
    background: {_ACCENT};
    border-radius: 1px;
}}
"""


# ══════════════════════════════════════════════════════════════════════════
#  ToggleSwitch
# ══════════════════════════════════════════════════════════════════════════
class ToggleSwitch(QWidget):
    toggled = Signal(bool)

    def __init__(self, checked: bool = False, parent=None):
        super().__init__(parent)
        self._checked = checked
        self._pos     = 1.0 if checked else 0.0
        self._target  = self._pos
        self.setFixedSize(38, 20)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self._timer = QTimer(self)
        self._timer.setInterval(10)
        self._timer.timeout.connect(self._tick)

    def isChecked(self):  return self._checked

    def setChecked(self, v: bool):
        self._checked = v
        self._pos = self._target = 1.0 if v else 0.0
        self.update()

    def mousePressEvent(self, _e):
        self._checked = not self._checked
        self._target  = 1.0 if self._checked else 0.0
        self._timer.start()
        self.toggled.emit(self._checked)

    def _tick(self):
        d = self._target - self._pos
        if abs(d) < 0.025:
            self._pos = self._target
            self._timer.stop()
        else:
            self._pos += d * 0.20
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        t = self._pos
        # off: dark border → on: indigo accent
        r = int(0x1D + (0x4A - 0x1D) * t)
        g = int(0x22 + (0x6C - 0x22) * t)
        b = int(0x30 + (0xF7 - 0x30) * t)
        p.setBrush(QColor(r, g, b))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(0, 0, 38, 20, 10, 10)
        thumb = int(1 + t * 18)
        p.setBrush(QColor("#EEF2FF"))
        p.drawEllipse(thumb, 1, 18, 18)


# ══════════════════════════════════════════════════════════════════════════
#  HotkeyButton
# ══════════════════════════════════════════════════════════════════════════
class HotkeyButton(QPushButton):
    hotkey_changed = Signal(str)
    _captured      = Signal(str)

    _BASE = f"""
        QPushButton {{
            background: {_INPUT}; color: {_TEXT};
            border: 1px solid {_BORDER}; border-radius: 7px;
            padding: 0 14px; font-size: 12px;
            font-family: 'Cascadia Code', 'Consolas', monospace;
            text-align: left;
            min-height: 34px;
        }}
        QPushButton:hover {{ border-color: {_BORDER_I}; }}
    """
    _LISTEN = f"""
        QPushButton {{
            background: {_INPUT}; color: {_ACCENT};
            border: 1px solid {_ACCENT}; border-radius: 7px;
            padding: 0 14px; font-size: 12px;
            font-family: 'Cascadia Code', 'Consolas', monospace;
            text-align: left;
            min-height: 34px;
        }}
    """

    def __init__(self, current: str = "", parent=None):
        super().__init__(parent)
        self._hotkey   = current
        self._listening = False
        self._hook      = None
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setStyleSheet(self._BASE)
        self._refresh()
        self.clicked.connect(self._start)
        self._captured.connect(self._done)

    def hotkey(self): return self._hotkey

    def set_hotkey(self, k: str):
        self._hotkey = k
        self._refresh()

    def _refresh(self):
        self.setText(self._hotkey if self._hotkey else "Click to set\u2026")

    def _start(self):
        if self._listening: return
        self._listening = True
        self.setText("Press a key\u2026")
        self.setStyleSheet(self._LISTEN)
        self._hook = keyboard.on_press(self._on_key)

    def _on_key(self, ev):
        self._captured.emit(self._hotkey if ev.name == "escape" else ev.name)

    @Slot(str)
    def _done(self, key: str):
        if self._hook:
            try: keyboard.unhook(self._hook)
            except Exception: pass
            self._hook = None
        self._listening = False
        self._hotkey    = key
        self._refresh()
        self.setStyleSheet(self._BASE)
        self.hotkey_changed.emit(key)

    def closeEvent(self, ev):
        if self._hook:
            try: keyboard.unhook(self._hook)
            except Exception: pass
        super().closeEvent(ev)


# ══════════════════════════════════════════════════════════════════════════
#  PositionPicker
# ══════════════════════════════════════════════════════════════════════════
class PositionPicker(QWidget):
    position_changed = Signal(str)

    _GRID = [
        ("top-left",    "top-center",    "top-right"),
        ("bottom-left", "bottom-center", "bottom-right"),
    ]

    def __init__(self, current="bottom-center", parent=None):
        super().__init__(parent)
        self._current  = current
        self._buttons: dict[str, QPushButton] = {}
        from PySide6.QtWidgets import QGridLayout
        lay = QGridLayout(self)
        lay.setSpacing(5)
        lay.setContentsMargins(0, 0, 0, 0)
        for r, row in enumerate(self._GRID):
            for c, pid in enumerate(row):
                btn = QPushButton()
                btn.setFixedSize(36, 22)
                btn.setCursor(QCursor(Qt.PointingHandCursor))
                btn.clicked.connect(lambda _, p=pid: self._pick(p))
                self._buttons[pid] = btn
                lay.addWidget(btn, r, c)
        self._redraw()

    def position(self): return self._current

    def setPosition(self, pos: str):
        self._current = pos
        self._redraw()

    def _pick(self, pos: str):
        self._current = pos
        self._redraw()
        self.position_changed.emit(pos)

    def _redraw(self):
        for pid, btn in self._buttons.items():
            if pid == self._current:
                btn.setStyleSheet(
                    f"QPushButton {{ background:{_ACCENT}; border:none; border-radius:5px; }}"
                )
            else:
                btn.setStyleSheet(f"""
                    QPushButton {{ background:{_BORDER}; border:none; border-radius:5px; }}
                    QPushButton:hover {{ background:{_BORDER_I}; }}
                """)


# ══════════════════════════════════════════════════════════════════════════
#  Helpers — layout primitives
# ══════════════════════════════════════════════════════════════════════════

def _sep():
    line = QFrame()
    line.setFrameShape(QFrame.HLine)
    line.setFixedHeight(1)
    line.setStyleSheet(f"background:{_SEP}; border:none;")
    return line


def _label(text: str) -> QLabel:
    l = QLabel(text)
    l.setStyleSheet(
        f"color:{_LABEL}; font-size:13px; "
        f"font-family:'Segoe UI Variable Text','Segoe UI',sans-serif;"
    )
    l.setFixedWidth(120)
    return l


class _Row(QWidget):
    """A single settings row with hover highlight."""

    def __init__(self, label: str, widget: QWidget, stretch=True, parent=None):
        super().__init__(parent)
        self.setFixedHeight(52)

        h = QHBoxLayout(self)
        h.setContentsMargins(20, 0, 20, 0)
        h.setSpacing(16)
        h.addWidget(_label(label))
        if stretch:
            h.addWidget(widget, 1)
        else:
            h.addWidget(widget)
            h.addStretch()

    def enterEvent(self, _e):
        self.setStyleSheet(f"background:{_ROW_HVR};")

    def leaveEvent(self, _e):
        self.setStyleSheet("")


class _Group(QWidget):
    """Vertically stacked rows, no visual container."""

    def __init__(self, *rows, parent=None):
        super().__init__(parent)
        self.setStyleSheet("QWidget { background: transparent; border: none; }")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        for i, row in enumerate(rows):
            lay.addWidget(row)
            if i < len(rows) - 1:
                lay.addWidget(_sep())


class _SectionHeader(QWidget):
    def __init__(self, title: str, desc: str, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 4)
        lay.setSpacing(4)

        t = QLabel(title)
        t.setStyleSheet(
            f"color:{_TEXT}; font-size:18px; font-weight:700; "
            f"font-family:'Segoe UI Variable Display','Segoe UI',sans-serif; "
            f"letter-spacing:-0.2px;"
        )
        d = QLabel(desc)
        d.setStyleSheet(
            f"color:{_MUTED}; font-size:12px; "
            f"font-family:'Segoe UI Variable Text','Segoe UI',sans-serif;"
        )

        lay.addWidget(t)
        lay.addWidget(d)


# ══════════════════════════════════════════════════════════════════════════
#  NavButton
# ══════════════════════════════════════════════════════════════════════════
class _NavBtn(QPushButton):
    def __init__(self, label: str, parent=None):
        super().__init__(label, parent)
        self.setCheckable(True)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setFixedHeight(32)
        self._set(False)

    def setActive(self, v: bool):
        self.setChecked(v)
        self._set(v)

    def _set(self, on: bool):
        if on:
            self.setStyleSheet(f"""
                QPushButton {{
                    background: {_NAV_ACT};
                    color: {_TEXT};
                    border: none;
                    border-radius: 7px;
                    padding: 0 14px;
                    font-size: 13px;
                    font-weight: 600;
                    font-family: 'Segoe UI Variable Text', 'Segoe UI', sans-serif;
                    text-align: left;
                }}
            """)
        else:
            self.setStyleSheet(f"""
                QPushButton {{
                    background: transparent;
                    color: {_MUTED};
                    border: none;
                    border-radius: 7px;
                    padding: 0 14px;
                    font-size: 13px;
                    font-weight: 400;
                    font-family: 'Segoe UI Variable Text', 'Segoe UI', sans-serif;
                    text-align: left;
                }}
                QPushButton:hover {{
                    background: {_ROW_HVR};
                    color: {_TEXT_DIM};
                }}
            """)


# ══════════════════════════════════════════════════════════════════════════
#  FadeStack — QStackedWidget with opacity cross-fade
# ══════════════════════════════════════════════════════════════════════════
class _FadeStack(QStackedWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._anim: QPropertyAnimation | None = None

    def switchTo(self, index: int):
        if index == self.currentIndex():
            return
        widget = self.widget(index)
        if widget is None:
            return

        fx = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(fx)
        self.setCurrentIndex(index)

        anim = QPropertyAnimation(fx, b"opacity", self)
        anim.setDuration(150)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.finished.connect(lambda: widget.setGraphicsEffect(None))
        anim.start(QAbstractAnimation.DeleteWhenStopped)
        self._anim = anim


# ══════════════════════════════════════════════════════════════════════════
#  SettingsDialog
# ══════════════════════════════════════════════════════════════════════════
class SettingsDialog(QMainWindow):
    """Mumblr Settings — normal resizable window."""

    config_saved = Signal(dict)

    def __init__(self, config: dict, parent=None):
        super().__init__(parent)
        self._config = dict(config)

        self.setWindowTitle("Mumblr \u2014 Settings")
        self.setMinimumSize(540, 460)
        self.resize(640, 560)
        self.setStyleSheet(_QSS)

        central = QWidget()
        central.setObjectName("root")
        self.setCentralWidget(central)

        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self._nav_btns: dict[str, _NavBtn] = {}
        root.addWidget(self._build_sidebar(), 0)
        root.addWidget(self._build_content(), 1)

        self._load_values()
        self._go("general")

    # ── Sidebar ────────────────────────────────────────────────────────

    def _build_sidebar(self) -> QWidget:
        sb = QWidget()
        sb.setFixedWidth(176)
        sb.setStyleSheet(f"""
            QWidget {{
                background: {_SIDEBAR};
                border-right: 1px solid {_SEP};
            }}
        """)

        lay = QVBoxLayout(sb)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        # ── Header / logo area
        hdr = QWidget()
        hdr.setFixedHeight(64)
        hdr.setStyleSheet(f"background: {_SIDEBAR}; border: none;")
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(16, 0, 16, 0)
        hl.setSpacing(10)

        logo = QLabel()
        _root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        svg_path  = os.path.join(_root_dir, "assets", "file.svg")
        if _HAS_SVG and os.path.exists(svg_path):
            rdr = QSvgRenderer(svg_path)
            pix = QPixmap(24, 24)
            pix.fill(Qt.transparent)
            ptr = QPainter(pix)
            rdr.render(ptr)
            ptr.end()
            logo.setPixmap(pix)
        logo.setFixedSize(24, 24)

        name = QLabel("Mumblr")
        name.setStyleSheet(
            f"color:{_TEXT}; font-size:14px; font-weight:700; "
            f"font-family:'Segoe UI Variable Display','Segoe UI',sans-serif; "
            f"border:none;"
        )

        hl.addWidget(logo)
        hl.addWidget(name)
        hl.addStretch()
        lay.addWidget(hdr)

        lay.addWidget(_sep())
        lay.addSpacing(8)

        # ── Nav items — padded container so pills have side margins
        nav_wrap = QWidget()
        nav_wrap.setStyleSheet("background: transparent; border: none;")
        nv = QVBoxLayout(nav_wrap)
        nv.setContentsMargins(10, 0, 10, 0)
        nv.setSpacing(2)

        for key, label in NAV_ITEMS:
            btn = _NavBtn(label)
            btn.clicked.connect(lambda _, k=key: self._go(k))
            self._nav_btns[key] = btn
            nv.addWidget(btn)

        lay.addWidget(nav_wrap)
        lay.addStretch()

        ver = QLabel("v1.0")
        ver.setStyleSheet(
            f"color:{_MUTED}; font-size:10px; "
            f"font-family:'Segoe UI Variable Text','Segoe UI',sans-serif; "
            f"padding:0 18px 14px; border:none;"
        )
        lay.addWidget(ver)

        return sb

    # ── Content area ───────────────────────────────────────────────────

    def _build_content(self) -> QWidget:
        wrap = QWidget()
        wrap.setStyleSheet(f"background:{_BG};")
        vl = QVBoxLayout(wrap)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(0)

        self._stack = _FadeStack()
        self._stack.setStyleSheet(f"background:{_BG};")
        self._pages: dict[str, int] = {}
        self._pages["general"] = self._stack.addWidget(self._page_general())
        self._pages["model"]   = self._stack.addWidget(self._page_model())
        self._pages["audio"]   = self._stack.addWidget(self._page_audio())
        self._pages["overlay"] = self._stack.addWidget(self._page_overlay())
        self._pages["hotkeys"] = self._stack.addWidget(self._page_hotkeys())

        vl.addWidget(self._stack, 1)
        vl.addWidget(self._build_footer())
        return wrap

    # ── Footer bar ─────────────────────────────────────────────────────

    def _build_footer(self) -> QWidget:
        bar = QWidget()
        bar.setFixedHeight(58)
        bar.setStyleSheet(f"""
            QWidget {{
                background: {_SIDEBAR};
                border-top: 1px solid {_SEP};
            }}
        """)
        hl = QHBoxLayout(bar)
        hl.setContentsMargins(24, 0, 24, 0)
        hl.setSpacing(10)

        cancel = QPushButton("Cancel")
        cancel.setFixedHeight(32)
        cancel.setCursor(QCursor(Qt.PointingHandCursor))
        cancel.setStyleSheet(f"""
            QPushButton {{
                background: transparent; color: {_TEXT_DIM};
                border: 1px solid {_BORDER}; border-radius: 7px;
                padding: 0 20px;
                font-size: 13px;
                font-family: 'Segoe UI Variable Text', 'Segoe UI', sans-serif;
            }}
            QPushButton:hover {{
                border-color: {_BORDER_I};
                color: {_TEXT};
            }}
        """)
        cancel.clicked.connect(self.close)

        save = QPushButton("Save changes")
        save.setFixedHeight(32)
        save.setCursor(QCursor(Qt.PointingHandCursor))
        save.setStyleSheet(f"""
            QPushButton {{
                background: {_GREEN}; color: white;
                border: none; border-radius: 7px;
                padding: 0 20px;
                font-size: 13px; font-weight: 600;
                font-family: 'Segoe UI Variable Text', 'Segoe UI', sans-serif;
            }}
            QPushButton:hover {{ background: {_GREEN_H}; }}
        """)
        save.clicked.connect(self._save)

        hl.addStretch()
        hl.addWidget(cancel)
        hl.addWidget(save)
        return bar

    # ── Nav switch ─────────────────────────────────────────────────────

    def _go(self, key: str):
        for k, btn in self._nav_btns.items():
            btn.setActive(k == key)
        self._stack.switchTo(self._pages[key])

    # ── Page factory ───────────────────────────────────────────────────

    def _page(self, title: str, desc: str, *groups) -> QWidget:
        container = QWidget()
        container.setStyleSheet(f"background:{_BG};")
        lay = QVBoxLayout(container)
        lay.setContentsMargins(28, 28, 28, 28)
        lay.setSpacing(16)
        lay.addWidget(_SectionHeader(title, desc))
        for g in groups:
            lay.addWidget(g)
        lay.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet(f"background:{_BG}; border:none;")
        scroll.setWidget(container)
        return scroll

    # ── Pages ──────────────────────────────────────────────────────────

    def _page_general(self) -> QWidget:
        self._hotkey_btn = HotkeyButton()
        self._auto_paste = ToggleSwitch()
        return self._page(
            "General", "Recording shortcut and paste behavior.",
            _Group(
                _Row("Hotkey", self._hotkey_btn),
                _Row("Auto-paste", self._auto_paste, stretch=False),
            ),
        )

    def _page_model(self) -> QWidget:
        self._model_combo = QComboBox()
        for v, l in MODELS:
            self._model_combo.addItem(l, v)

        self._lang_combo = QComboBox()
        for v, l in LANGUAGES:
            self._lang_combo.addItem(l, v)

        # Device pill toggle
        self._device_btns: dict[str, QPushButton] = {}
        pill_w = QWidget()
        pill_w.setStyleSheet("background:transparent; border:none;")
        pl = QHBoxLayout(pill_w)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.setSpacing(6)
        for dev in ("cuda", "cpu"):
            b = QPushButton(dev.upper())
            b.setFixedHeight(30)
            b.setCursor(QCursor(Qt.PointingHandCursor))
            b.clicked.connect(lambda _, d=dev: self._pick_device(d))
            self._device_btns[dev] = b
            pl.addWidget(b)
        pl.addStretch()
        self._selected_device = "cuda"
        self._refresh_device_styles()

        # Beam slider
        beam_w = QWidget()
        beam_w.setStyleSheet("background:transparent; border:none;")
        bl = QHBoxLayout(beam_w)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(12)
        self._beam_slider = QSlider(Qt.Horizontal)
        self._beam_slider.setRange(1, 5)
        self._beam_label  = QLabel("3")
        self._beam_label.setFixedWidth(14)
        self._beam_label.setAlignment(Qt.AlignCenter)
        self._beam_label.setStyleSheet(f"color:{_TEXT}; font-size:13px;")
        self._beam_slider.valueChanged.connect(lambda v: self._beam_label.setText(str(v)))
        bl.addWidget(self._beam_slider, 1)
        bl.addWidget(self._beam_label)

        return self._page(
            "Model", "Whisper model, language, and inference settings.",
            _Group(
                _Row("Model", self._model_combo),
                _Row("Language", self._lang_combo),
            ),
            _Group(
                _Row("Device", pill_w, stretch=False),
                _Row("Beam size", beam_w),
            ),
        )

    def _page_audio(self) -> QWidget:
        self._input_combo = QComboBox()
        self._input_combo.addItem("System Default", None)
        try:
            for i, d in enumerate(sd.query_devices()):
                if d["max_input_channels"] > 0:
                    self._input_combo.addItem(f"[{i}]  {d['name']}", i)
        except Exception:
            pass
        self._vad_toggle = ToggleSwitch()
        return self._page(
            "Audio", "Microphone selection and voice activity detection.",
            _Group(
                _Row("Input device", self._input_combo),
                _Row("VAD filter", self._vad_toggle, stretch=False),
            ),
        )

    def _page_overlay(self) -> QWidget:
        self._pos_picker = PositionPicker()

        opa_w = QWidget()
        opa_w.setStyleSheet("background:transparent; border:none;")
        ol = QHBoxLayout(opa_w)
        ol.setContentsMargins(0, 0, 0, 0)
        ol.setSpacing(12)
        self._opa_slider = QSlider(Qt.Horizontal)
        self._opa_slider.setRange(30, 100)
        self._opa_label  = QLabel("90%")
        self._opa_label.setFixedWidth(34)
        self._opa_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self._opa_label.setStyleSheet(f"color:{_TEXT}; font-size:13px;")
        self._opa_slider.valueChanged.connect(lambda v: self._opa_label.setText(f"{v}%"))
        ol.addWidget(self._opa_slider, 1)
        ol.addWidget(self._opa_label)

        return self._page(
            "Overlay", "Position and opacity of the recording overlay.",
            _Group(
                _Row("Position", self._pos_picker, stretch=False),
                _Row("Opacity", opa_w),
            ),
        )

    def _page_hotkeys(self) -> QWidget:
        self._model_hk  = HotkeyButton()
        self._enable_hk = HotkeyButton()
        return self._page(
            "Hotkeys", "Additional global keyboard shortcuts.",
            _Group(
                _Row("Toggle model", self._model_hk),
                _Row("Enable / Disable", self._enable_hk),
            ),
        )

    # ── Device pills ───────────────────────────────────────────────────

    def _pick_device(self, dev: str):
        self._selected_device = dev
        self._refresh_device_styles()

    def _refresh_device_styles(self):
        for dev, btn in self._device_btns.items():
            if dev == self._selected_device:
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background: {_ACCENT}; color: white;
                        border: none; border-radius: 7px;
                        font-size: 12px; font-weight: 600;
                        font-family: 'Segoe UI Variable Text', 'Segoe UI', sans-serif;
                        padding: 0 18px; min-width: 54px;
                    }}
                    QPushButton:hover {{ background: {_ACCENT_H}; }}
                """)
            else:
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background: {_PILL_OFF}; color: {_MUTED};
                        border: 1px solid {_BORDER}; border-radius: 7px;
                        font-size: 12px;
                        font-family: 'Segoe UI Variable Text', 'Segoe UI', sans-serif;
                        padding: 0 18px; min-width: 54px;
                    }}
                    QPushButton:hover {{ color: {_TEXT_DIM}; border-color: {_BORDER_I}; }}
                """)

    # ── Load / Save ────────────────────────────────────────────────────

    def _load_values(self):
        c = self._config
        self._hotkey_btn.set_hotkey(c.get("hotkey", "right ctrl"))
        self._auto_paste.setChecked(c.get("auto_paste", True))

        model = c.get("model_size", "medium")
        for i in range(self._model_combo.count()):
            if self._model_combo.itemData(i) == model:
                self._model_combo.setCurrentIndex(i); break

        lang = c.get("language", "en")
        for i in range(self._lang_combo.count()):
            if self._lang_combo.itemData(i) == lang:
                self._lang_combo.setCurrentIndex(i); break

        self._selected_device = c.get("device", "cuda")
        self._refresh_device_styles()
        self._beam_slider.setValue(c.get("beam_size", 3))

        dev_idx = c.get("device_index", None)
        if dev_idx is not None:
            for i in range(self._input_combo.count()):
                if self._input_combo.itemData(i) == dev_idx:
                    self._input_combo.setCurrentIndex(i); break

        self._vad_toggle.setChecked(c.get("vad_filter", True))
        self._pos_picker.setPosition(c.get("overlay_position", "bottom-center"))
        self._opa_slider.setValue(int(c.get("overlay_opacity", 0.9) * 100))
        self._model_hk.set_hotkey(c.get("model_hotkey", ""))
        self._enable_hk.set_hotkey(c.get("enable_hotkey", ""))

    def _save(self):
        new = {
            "hotkey":           self._hotkey_btn.hotkey(),
            "model_size":       self._model_combo.currentData(),
            "language":         self._lang_combo.currentData(),
            "device":           self._selected_device,
            "compute_type":     "float16" if self._selected_device == "cuda" else "int8",
            "vad_filter":       self._vad_toggle.isChecked(),
            "beam_size":        self._beam_slider.value(),
            "auto_paste":       self._auto_paste.isChecked(),
            "overlay_position": self._pos_picker.position(),
            "overlay_opacity":  self._opa_slider.value() / 100.0,
            "device_index":     self._input_combo.currentData(),
            "model_hotkey":     self._model_hk.hotkey(),
            "enable_hotkey":    self._enable_hk.hotkey(),
        }
        self.config_saved.emit(new)
        self.close()

    def closeEvent(self, event):
        for btn in (self._hotkey_btn, self._model_hk, self._enable_hk):
            if btn._hook:
                try: keyboard.unhook(btn._hook)
                except Exception: pass
                btn._hook = None
        super().closeEvent(event)
