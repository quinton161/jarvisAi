from __future__ import annotations

import json
import math
import os
import platform
import random
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil

from PyQt6.QtCore import (
    QEasingCurve, QMimeData, QObject, QPointF, QRectF, QSize, Qt,
    QTimer, QUrl, pyqtSignal,
)
from PyQt6.QtGui import (
    QBrush, QColor, QConicalGradient, QDragEnterEvent, QDropEvent,
    QFont, QFontDatabase, QFontMetrics, QKeySequence, QLinearGradient,
    QPainter, QPainterPath, QPen, QPixmap, QRadialGradient, QShortcut,
)
from PyQt6.QtWidgets import (
    QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QMainWindow, QPushButton, QScrollArea, QSizePolicy, QTextEdit,
    QVBoxLayout, QWidget, QProgressBar, QGraphicsDropShadowEffect,
)


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent


BASE_DIR   = _base_dir()
CONFIG_DIR = BASE_DIR / "config"
API_FILE   = CONFIG_DIR / "api_keys.json"

_DEFAULT_W, _DEFAULT_H = 1280, 800
_MIN_W,     _MIN_H     = 960, 640
_LEFT_W  = 220
_RIGHT_W = 400

_OS = platform.system()


# ── Colour palette ──────────────────────────────────────────────────────────
class C:
    BG        = "#050505"
    DARK      = "#0a0a0f"
    PANEL     = "#0d0d18"
    PANEL2    = "#10101c"
    GLASS     = "#13132000"          # fully transparent — painted by hand
    BORDER    = "#2a1a4e"
    BORDER_A  = "#3d2870"
    BORDER_B  = "#6040b0"
    PRI       = "#c084fc"            # soft purple
    PRI_BRIGHT= "#e040fb"            # vivid violet
    PRI_SOFT  = "#a855f7"
    PRI_DIM   = "#6d28d9"
    PRI_GHO   = "#1a0a2e"
    ACC       = "#f0abfc"            # lilac accent
    ACC2      = "#e879f9"
    GREEN     = "#4ade80"
    GREEN_D   = "#166534"
    RED       = "#f87171"
    MUTED_C   = "#fb7185"
    TEXT      = "#f3e8ff"
    TEXT_MED  = "#c4b5fd"
    TEXT_DIM  = "#7c3aed"
    WHITE     = "#faf5ff"
    BAR_BG    = "#1a0a2e"
    GLOW_PRI  = 120
    RADIUS    = 10
    SPACE_1   = 6
    SPACE_2   = 10
    SPACE_3   = 14
    SPACE_4   = 18
    LOG_MAX_ENTRIES = 80


_LOG_TAG_META: dict[str, tuple[str, str, str]] = {
    "you":  ("YOU",    C.WHITE,   C.WHITE),
    "ai":   ("JARVIS", C.PRI,     C.PRI),
    "sys":  ("SYS",    C.ACC2,    C.ACC2),
    "file": ("FILE",   C.GREEN,   C.GREEN),
    "err":  ("ERR",    C.RED,     C.RED),
}


def qcol(h: str, a: int = 255) -> QColor:
    c = QColor(h); c.setAlpha(a); return c


def glow_pen(color: str, width: float = 2.0, alpha: int = 120) -> QPen:
    return QPen(qcol(color, alpha), width)


def draw_glow_stroke(p: QPainter, rect: QRectF, color: str,
                     radius: float = 6.0, layers: int = 5):
    for i in range(layers, 0, -1):
        a = max(8, int(70 * i / layers))
        w = 1.0 + (layers - i) * 1.0
        p.setPen(QPen(qcol(color, a), w))
        p.setBrush(Qt.BrushStyle.NoBrush)
        inset = (layers - i) * 1.2
        p.drawRoundedRect(
            rect.adjusted(inset, inset, -inset, -inset), radius, radius
        )


def glow_fill_rect(p: QPainter, rect: QRectF, color: str, radius: float = 4.0):
    for i in range(4, 0, -1):
        a = max(6, int(50 * i / 4))
        expand = (5 - i) * 2
        p.setBrush(QBrush(qcol(color, a)))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(
            rect.adjusted(-expand, -expand, expand, expand),
            radius + expand, radius + expand,
        )


def glass_panel(p: QPainter, rect: QRectF, radius: float = C.RADIUS,
                border: str = C.BORDER_A, bg_alpha: int = 90):
    """Draw a glassmorphism panel."""
    # Background fill
    bg = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    bg.setColorAt(0.0, qcol("#1e103a", bg_alpha))
    bg.setColorAt(1.0, qcol("#0d0820", bg_alpha - 20))
    p.setBrush(QBrush(bg))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(rect, radius, radius)
    # Purple tint shimmer top
    shimmer = QLinearGradient(rect.topLeft(), QPointF(rect.right(), rect.top() + 40))
    shimmer.setColorAt(0.0, qcol(C.PRI, 20))
    shimmer.setColorAt(1.0, qcol(C.PRI, 0))
    p.setBrush(QBrush(shimmer))
    p.drawRoundedRect(rect, radius, radius)
    # Border glow
    for layer in range(3, 0, -1):
        a = max(30, int(120 * layer / 3))
        p.setPen(QPen(qcol(border, a), layer * 0.7))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)


def neon_border_qss(color: str = C.BORDER_B, bg: str = "#0d0820") -> str:
    return (
        f"background: {bg}; "
        f"border: 1px solid {color}; "
        f"border-radius: {C.RADIUS}px;"
    )


def input_style_purple() -> str:
    return f"""
        QLineEdit {{
            background: #0d0820;
            color: {C.WHITE};
            border: 1px solid {C.BORDER_A};
            border-radius: {C.RADIUS - 3}px;
            padding: 4px 10px;
        }}
        QLineEdit:focus {{
            border: 1px solid {C.PRI};
            background: #160a2e;
        }}
    """


def _parse_log_tag(text: str) -> tuple[str, str]:
    tl = text.lower()
    if tl.startswith("you:"):
        return "you", text[4:].strip()
    if tl.startswith("jarvis:"):
        return "ai", text[7:].strip()
    if tl.startswith("file:"):
        return "file", text[5:].strip()
    if tl.startswith("sys:"):
        return "sys", text[4:].strip()
    if "err" in tl:
        return "err", text
    return "sys", text


def button_style_purple(variant: str = "neutral", pulse: bool = False) -> str:
    palettes = {
        "primary": ("#1e0a3e", C.PRI,     C.BORDER_B, "#2d1050", C.PRI),
        "success": ("#0b2218", C.GREEN,   C.GREEN_D,  "#123020", C.GREEN),
        "danger":  ("#2d0818", C.MUTED_C, C.MUTED_C,  "#3a1020", C.MUTED_C),
        "neutral": (C.PANEL2,  C.TEXT_MED, C.BORDER,  "#1a0a2e", C.BORDER_B),
    }
    bg, fg, bd, hover, glow = palettes.get(variant, palettes["neutral"])
    pulse_bd = f"border: 1px solid {glow};" if pulse else f"border: 1px solid {bd};"
    return f"""
        QPushButton {{
            background: {bg};
            color: {fg};
            {pulse_bd}
            border-radius: {C.RADIUS - 3}px;
        }}
        QPushButton:hover {{
            background: {hover};
            border: 1px solid {glow};
            color: {C.WHITE};
        }}
    """


# ── System metrics ───────────────────────────────────────────────────────────
class _SysMetrics:
    def __init__(self):
        self.cpu  = 0.0
        self.mem  = 0.0
        self.net  = 0.0
        self.gpu  = -1.0
        self.tmp  = -1.0
        self._lock = threading.Lock()
        self._last_net   = psutil.net_io_counters()
        self._last_net_t = time.time()
        self._running = True
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while self._running:
            try:
                self._update()
            except Exception:
                pass
            time.sleep(1.5)

    def _update(self):
        cpu = psutil.cpu_percent(interval=None)
        mem = psutil.virtual_memory().percent
        nc  = psutil.net_io_counters()
        now = time.time()
        dt  = now - self._last_net_t
        net = 0.0
        if dt > 0:
            sent = (nc.bytes_sent - self._last_net.bytes_sent) / dt
            recv = (nc.bytes_recv - self._last_net.bytes_recv) / dt
            net  = (sent + recv) / (1024 * 1024)
        self._last_net   = nc
        self._last_net_t = now
        gpu = self._get_gpu()
        tmp = self._get_temp()
        with self._lock:
            self.cpu = cpu; self.mem = mem
            self.net = net; self.gpu = gpu; self.tmp = tmp

    def _get_gpu(self) -> float:
        try:
            r = subprocess.run(
                ["nvidia-smi", "--query-gpu=utilization.gpu",
                 "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=2,
            )
            if r.returncode == 0:
                vals = [float(v.strip()) for v in r.stdout.strip().split("\n") if v.strip()]
                if vals:
                    return sum(vals) / len(vals)
        except Exception:
            pass
        return -1.0

    def _get_temp(self) -> float:
        try:
            temps = psutil.sensors_temperatures()
            candidates = ["coretemp", "k10temp", "cpu_thermal", "acpitz",
                          "cpu-thermal", "zenpower"]
            for name in candidates:
                if name in temps and temps[name]:
                    return temps[name][0].current
            for entries in temps.values():
                if entries:
                    return entries[0].current
        except Exception:
            pass
        if _OS == "Windows":
            try:
                r = subprocess.run(
                    ["powershell", "-Command",
                     "(Get-WmiObject MSAcpi_ThermalZoneTemperature -Namespace root/wmi)"
                     ".CurrentTemperature"],
                    capture_output=True, text=True, timeout=3,
                )
                if r.returncode == 0 and r.stdout.strip():
                    raw = float(r.stdout.strip().split("\n")[0])
                    return (raw / 10.0) - 273.15
            except Exception:
                pass
        return -1.0

    def snapshot(self) -> dict:
        with self._lock:
            return dict(cpu=self.cpu, mem=self.mem, net=self.net,
                        gpu=self.gpu, tmp=self.tmp)


_metrics = _SysMetrics()


# ── Purple Metric Bar ────────────────────────────────────────────────────────
class MetricBar(QWidget):
    def __init__(self, label: str, color: str = C.PRI, parent=None):
        super().__init__(parent)
        self._label = label
        self._color = color
        self._value = 0.0
        self._text  = "--"
        self.setFixedHeight(44)
        self.setMinimumWidth(80)

    def set_value(self, pct: float, text: str):
        self._value = max(0.0, min(100.0, pct))
        self._text  = text
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W, H = self.width(), self.height()
        rect = QRectF(1, 1, W - 2, H - 2)
        glass_panel(p, rect, 6, C.BORDER, 60)

        bar_h  = 3
        bar_y  = H - bar_h - 6
        bar_w  = W - 14
        bar_x  = 7
        fill_w = int(bar_w * self._value / 100)

        p.setBrush(QBrush(qcol(C.BAR_BG)))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(bar_x, bar_y, bar_w, bar_h), 2, 2)

        if self._value > 85:   bar_hex = C.RED
        elif self._value > 65: bar_hex = "#f59e0b"
        else:                  bar_hex = self._color

        if fill_w > 0:
            fr = QRectF(bar_x, bar_y, fill_w, bar_h)
            glow_fill_rect(p, fr, bar_hex, 2)
            g = QLinearGradient(fr.left(), 0, fr.right(), 0)
            g.setColorAt(0, qcol(bar_hex, 180))
            g.setColorAt(1, qcol(bar_hex))
            p.setBrush(QBrush(g))
            p.drawRoundedRect(fr, 2, 2)

        p.setFont(QFont("Courier New", 8, QFont.Weight.Bold))
        p.setPen(QPen(qcol(C.TEXT_DIM), 1))
        p.drawText(QRectF(9, 5, 50, 14),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   self._label)
        p.setFont(QFont("Courier New", 9, QFont.Weight.Bold))
        p.setPen(QPen(qcol(bar_hex if self._text != "--" else C.TEXT_DIM), 1))
        p.drawText(QRectF(0, 4, W - 7, 16),
                   Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                   self._text)


# ── Orb (Jarvis AI Core) ─────────────────────────────────────────────────────
class OrbCanvas(QWidget):
    """Animated glowing purple energy sphere — Jarvis AI core."""

    def __init__(self, face_path: str, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setMinimumSize(300, 300)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self.muted    = False
        self.speaking = False
        self.state    = "INITIALISING"

        self._tick       = 0
        self._halo       = 60.0
        self._tgt_halo   = 60.0
        self._scale      = 1.0
        self._tgt_scale  = 1.0
        self._last_t     = time.time()
        self._blink      = True
        self._blink_tick = 0
        self._scanline_y = 0.0

        # Orbital rings angle offsets
        self._orb_rot  = [0.0, 60.0, 120.0]

        # Pulse rings expanding outward
        self._pulses: list[float] = [0.0, 40.0, 80.0]

        # Floating particles
        self._particles: list[list[float]] = []
        # Ambient background particles
        self._amb: list[list[float]] = []
        for _ in range(50):
            self._amb.append([
                random.uniform(0, 1),
                random.uniform(0, 1),
                random.uniform(0.3, 1.2),
                random.uniform(0.1, 0.5),
            ])

        # Face image
        self._face_px: QPixmap | None = None
        self._load_face(face_path)

        # Energy trails
        self._trail_pts: list[tuple[float, float, float]] = []  # x,y,life

        self._tmr = QTimer(self)
        self._tmr.timeout.connect(self._step)
        self._tmr.start(16)

    def _load_face(self, path: str):
        try:
            from PIL import Image, ImageDraw
            import io
            img = Image.open(path).convert("RGBA")
            sz  = min(img.size)
            img = img.resize((sz, sz), Image.LANCZOS)
            mk  = Image.new("L", (sz, sz), 0)
            ImageDraw.Draw(mk).ellipse((2, 2, sz - 2, sz - 2), fill=255)
            img.putalpha(mk)
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            px = QPixmap(); px.loadFromData(buf.getvalue())
            self._face_px = px
        except Exception:
            self._face_px = None

    def _step(self):
        self._tick += 1
        now = time.time()
        dt  = now - self._last_t

        # Target halo intensity
        if now - self._last_t > (0.10 if self.speaking else 0.45):
            if self.speaking:
                self._tgt_scale = random.uniform(1.07, 1.15)
                self._tgt_halo  = random.uniform(155, 210)
            elif self.muted:
                self._tgt_scale = random.uniform(0.998, 1.002)
                self._tgt_halo  = random.uniform(15, 30)
            else:
                self._tgt_scale = random.uniform(1.001, 1.009)
                self._tgt_halo  = random.uniform(52, 80)
            self._last_t = now

        sp = 0.40 if self.speaking else 0.14
        self._scale += (self._tgt_scale - self._scale) * sp
        self._halo  += (self._tgt_halo  - self._halo)  * sp

        # Orbital ring rotation
        speeds = [1.1, -0.75, 1.8] if self.speaking else [0.45, -0.28, 0.82]
        for i, s in enumerate(speeds):
            self._orb_rot[i] = (self._orb_rot[i] + s) % 360

        # Pulse rings
        W = self.width(); H = self.height()
        fw  = min(W, H)
        lim = fw * 0.76
        spd = 3.8 if self.speaking else 1.8
        self._pulses = [r + spd for r in self._pulses if r + spd < lim]
        if len(self._pulses) < 4 and random.random() < (0.08 if self.speaking else 0.03):
            self._pulses.append(0.0)

        # Orb particles
        cx, cy = W / 2, H / 2
        if self.speaking and random.random() < 0.32:
            ang = random.uniform(0, 2 * math.pi)
            r_s = fw * 0.26
            self._particles.append([
                cx + math.cos(ang) * r_s,
                cy + math.sin(ang) * r_s,
                math.cos(ang) * random.uniform(1.0, 2.8),
                math.sin(ang) * random.uniform(1.0, 2.8) - 0.3,
                1.0,
                random.choice([C.PRI, C.ACC, C.PRI_BRIGHT, C.WHITE]),
            ])
        self._particles = [
            [p[0]+p[2], p[1]+p[3], p[2]*0.97, p[3]*0.97, p[4]-0.030, p[5]]
            for p in self._particles if p[4] > 0
        ]

        # Ambient particles drift
        for a in self._amb:
            a[1] -= a[2] * 0.0015
            if a[1] < -0.05:
                a[0] = random.uniform(0, 1)
                a[1] = 1.05
                a[2] = random.uniform(0.3, 1.2)
                a[3] = random.uniform(0.1, 0.5)

        # Blink
        self._blink_tick += 1
        if self._blink_tick >= 36:
            self._blink = not self._blink
            self._blink_tick = 0

        self._scanline_y = (self._scanline_y + (2.0 if self.speaking else 0.9)) % max(H, 1)
        self.update()

    def _state_color(self) -> str:
        if self.muted:            return C.MUTED_C
        if self.speaking:         return C.PRI_BRIGHT
        if self.state == "LISTENING":    return C.GREEN
        if self.state in ("THINKING", "PROCESSING"): return C.ACC2
        return C.PRI

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W, H = self.width(), self.height()
        cx, cy = W / 2, H / 2
        fw = min(W, H)

        # ── Background
        bg = QLinearGradient(0, 0, 0, H)
        bg.setColorAt(0, qcol("#0a0615"))
        bg.setColorAt(1, qcol(C.BG))
        p.fillRect(self.rect(), QBrush(bg))

        # ── Vignette
        vig = QRadialGradient(QPointF(cx, cy), fw * 0.80)
        vig.setColorAt(0.0, qcol(C.BG, 0))
        vig.setColorAt(1.0, qcol("#000000", 160))
        p.fillRect(self.rect(), QBrush(vig))

        # ── Ambient floating particles (background)
        for a in self._amb:
            ax, ay = a[0] * W, a[1] * H
            a_alpha = int(a[3] * 80)
            p.setBrush(QBrush(qcol(C.PRI, a_alpha)))
            p.setPen(Qt.PenStyle.NoPen)
            r = 1.2
            p.drawEllipse(QPointF(ax, ay), r, r)

        # ── Grid dots
        step = 48
        p.setPen(QPen(qcol(C.BORDER, 22), 1))
        for gx in range(0, W + step, step):
            for gy in range(0, H + step, step):
                p.drawPoint(gx, gy)

        state_col = self._state_color()
        r_face = fw * 0.30

        # ── Deep core aura
        core = QRadialGradient(QPointF(cx, cy), r_face * 2.5)
        core.setColorAt(0.0, qcol(C.PRI, 55 if not self.muted else 20))
        core.setColorAt(0.5, qcol(C.PRI_DIM, 18))
        core.setColorAt(1.0, qcol(C.BG, 0))
        p.setBrush(QBrush(core))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QRectF(cx - r_face*2.5, cy - r_face*2.5,
                             r_face*5.0, r_face*5.0))

        # ── Outer rim glow
        rim_r = fw * 0.52
        for i in range(6, 0, -1):
            a = max(0, int(40 * i / 6))
            p.setPen(QPen(qcol(state_col, a), 1.2 + i * 0.35))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QRectF(cx - rim_r - i*2, cy - rim_r - i*2,
                                 (rim_r + i*2)*2, (rim_r + i*2)*2))

        # ── Multi-pass halo bloom
        for i in range(14):
            r    = r_face * (1.90 - i * 0.070)
            frc  = 1.0 - i / 14
            a    = max(0, min(255, int(self._halo * 0.100 * frc)))
            col  = qcol(C.MUTED_C if self.muted else state_col, a)
            w    = 2.8 if i < 3 else 1.3
            p.setPen(QPen(col, w)); p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QRectF(cx - r, cy - r, r*2, r*2))

        # ── Pulse rings
        for pr in self._pulses:
            frac = pr / (fw * 0.76)
            a    = max(0, int(240 * (1.0 - frac)))
            col  = qcol(C.MUTED_C if self.muted else C.PRI, a)
            p.setPen(QPen(col, 1.8)); p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QRectF(cx - pr, cy - pr, pr*2, pr*2))

        # ── Spinning orbital arcs
        for idx, (r_frac, w_r, arc_l, gap) in enumerate(
            [(0.50, 2.5, 110, 75), (0.42, 1.8, 75, 52), (0.34, 1.2, 52, 38)]
        ):
            ring_r = fw * r_frac
            base   = self._orb_rot[idx]
            a_val  = max(0, min(255, int(self._halo * (1.0 - idx * 0.20))))
            col    = qcol(C.MUTED_C if self.muted else C.PRI, a_val)
            p.setPen(QPen(col, w_r)); p.setBrush(Qt.BrushStyle.NoBrush)
            rect_  = QRectF(cx - ring_r, cy - ring_r, ring_r*2, ring_r*2)
            angle  = base
            while angle < base + 360:
                p.drawArc(rect_, int(angle*16), int(arc_l*16))
                angle += arc_l + gap

        # ── Radial connector lines
        p.setPen(QPen(qcol(state_col, 48), 1))
        for deg in range(0, 360, 45):
            rad = math.radians(deg + self._orb_rot[0])
            r1, r2 = fw * 0.33, fw * 0.48
            p.drawLine(
                QPointF(cx + r1*math.cos(rad), cy - r1*math.sin(rad)),
                QPointF(cx + r2*math.cos(rad), cy - r2*math.sin(rad)),
            )

        # ── Tick marks
        t_out, t_in = fw * 0.500, fw * 0.476
        p.setPen(QPen(qcol(C.PRI, 110), 1))
        for deg in range(0, 360, 10):
            rad = math.radians(deg)
            inn = t_in if deg % 30 == 0 else t_in + 7
            p.drawLine(
                QPointF(cx + t_out*math.cos(rad), cy - t_out*math.sin(rad)),
                QPointF(cx + inn *math.cos(rad), cy - inn *math.sin(rad)),
            )

        # ── Crosshair
        ch_r, gap_h = fw * 0.52, fw * 0.16
        p.setPen(QPen(qcol(C.PRI, int(self._halo * 0.55)), 1))
        p.drawLine(QPointF(cx - ch_r, cy), QPointF(cx - gap_h, cy))
        p.drawLine(QPointF(cx + gap_h, cy), QPointF(cx + ch_r, cy))
        p.drawLine(QPointF(cx, cy - ch_r), QPointF(cx, cy - gap_h))
        p.drawLine(QPointF(cx, cy + gap_h), QPointF(cx, cy + ch_r))

        # ── Corner brackets
        bl = 28
        hl, hr = cx - fw//2, cx + fw//2
        ht, hb = cy - fw//2, cy + fw//2
        p.setPen(QPen(qcol(C.PRI_BRIGHT, 190), 2))
        for bx, by, dx, dy in [(hl,ht,1,1),(hr,ht,-1,1),(hl,hb,1,-1),(hr,hb,-1,-1)]:
            p.drawLine(QPointF(bx, by), QPointF(bx + dx*bl, by))
            p.drawLine(QPointF(bx, by), QPointF(bx, by + dy*bl))

        # ── Orb sphere
        fsz = int(fw * 0.62 * self._scale)
        if self._face_px:
            scaled = self._face_px.scaled(
                fsz, fsz,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            p.drawPixmap(int(cx - fsz/2), int(cy - fsz/2), scaled)
        else:
            # Procedural purple energy sphere
            orb_r = int(fw * 0.26 * self._scale)
            # Outer glow layers
            for i in range(10, 0, -1):
                r2  = int(orb_r * 1.4 * i / 10)
                frc = i / 10
                a   = max(0, min(255, int(self._halo * 1.0 * frc * 0.6)))
                p.setBrush(QBrush(qcol(C.PRI_DIM, a)))
                p.setPen(Qt.PenStyle.NoPen)
                p.drawEllipse(QRectF(cx - r2, cy - r2, r2*2, r2*2))
            # Core sphere gradient
            sphere_grad = QRadialGradient(QPointF(cx - orb_r*0.28, cy - orb_r*0.28), orb_r)
            sphere_grad.setColorAt(0.00, qcol("#ffffff", 200))
            sphere_grad.setColorAt(0.20, qcol(C.ACC, 230))
            sphere_grad.setColorAt(0.55, qcol(C.PRI, 240))
            sphere_grad.setColorAt(0.80, qcol(C.PRI_DIM, 220))
            sphere_grad.setColorAt(1.00, qcol("#1a0040", 240))
            p.setBrush(QBrush(sphere_grad))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QRectF(cx - orb_r, cy - orb_r, orb_r*2, orb_r*2))
            # Inner bright core
            inner = QRadialGradient(QPointF(cx - orb_r*0.2, cy - orb_r*0.2), orb_r*0.45)
            inner.setColorAt(0.0, qcol("#ffffff", int(self._halo * 1.2)))
            inner.setColorAt(1.0, qcol(C.PRI_BRIGHT, 0))
            p.setBrush(QBrush(inner))
            p.drawEllipse(QRectF(cx - orb_r, cy - orb_r, orb_r*2, orb_r*2))
            # Energy swirl arcs on sphere
            p.setPen(QPen(qcol(C.WHITE, int(self._halo * 0.6)), 1.0))
            swirl_rect = QRectF(cx - orb_r*0.7, cy - orb_r*0.7, orb_r*1.4, orb_r*1.4)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawArc(swirl_rect, int(self._orb_rot[0]*16), int(80*16))
            p.drawArc(swirl_rect, int((self._orb_rot[0]+180)*16), int(60*16))
            # Label
            p.setPen(QPen(qcol(C.WHITE, min(255, int(self._halo * 2.2))), 1))
            p.setFont(QFont("Courier New", 11, QFont.Weight.Bold))
            p.drawText(QRectF(cx - 80, cy - 12, 160, 24),
                       Qt.AlignmentFlag.AlignCenter, "J.A.R.V.I.S")

        # ── Orb particles
        for pt in self._particles:
            a = max(0, min(255, int(pt[4] * 255)))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(qcol(str(pt[5]), a)))
            p.drawEllipse(QPointF(pt[0], pt[1]), 2.8, 2.8)

        # ── Status text
        sy = cy + fw * 0.42
        if self.muted:
            txt, col = "⊘  MUTED",     qcol(C.MUTED_C)
        elif self.speaking:
            txt, col = "●  SPEAKING",  qcol(C.ACC)
        elif self.state == "THINKING":
            sym = "◈" if self._blink else "◇"
            txt, col = f"{sym}  THINKING",   qcol(C.ACC2)
        elif self.state == "PROCESSING":
            sym = "▷" if self._blink else "▶"
            txt, col = f"{sym}  PROCESSING", qcol(C.ACC2)
        elif self.state == "LISTENING":
            sym = "●" if self._blink else "○"
            txt, col = f"{sym}  LISTENING",  qcol(C.GREEN)
        else:
            sym = "●" if self._blink else "○"
            txt, col = f"{sym}  {self.state}", qcol(C.PRI)

        p.setPen(QPen(col, 1))
        p.setFont(QFont("Courier New", 12, QFont.Weight.Bold))
        p.drawText(QRectF(0, sy, W, 26), Qt.AlignmentFlag.AlignCenter, txt)

        # ── Waveform below status
        wy = sy + 30
        N, bw = 40, 7
        wx0 = (W - N*bw) / 2
        for i in range(N):
            if self.muted:
                hgt, cl = 2, qcol(C.MUTED_C)
            elif self.speaking:
                hgt = random.randint(3, 22)
                cl  = qcol(C.PRI_BRIGHT if hgt > 14 else C.PRI_DIM)
            else:
                hgt = int(3 + 2.5 * math.sin(self._tick*0.09 + i*0.6))
                cl  = qcol(C.BORDER_B)
            p.fillRect(QRectF(wx0 + i*bw, wy + 22 - hgt, bw - 1, hgt), cl)

        # ── Scanlines overlay
        p.setPen(QPen(qcol(C.PRI, 8), 1))
        y = int(self._scanline_y)
        while y < H:
            p.drawLine(0, y, W, y)
            y += 4


# ── Log entry row ────────────────────────────────────────────────────────────
class _LogEntryRow(QWidget):
    def __init__(self, tag: str, ts: str, fade: float = 1.0, parent=None):
        super().__init__(parent)
        self._tag   = tag
        self._ts    = ts
        self._text  = ""
        self._fade  = fade
        self._active      = False
        self._cursor_on   = True
        self._glow_until  = 0.0
        self.setMinimumHeight(48)

    def set_active(self, active: bool):
        self._active = active; self.update()

    def set_text(self, text: str):
        self._text = text; self._recalc_height(); self.update()

    def finish(self):
        self._active     = False
        self._glow_until = time.time() + 2.0
        self._recalc_height(); self.update()

    def set_fade(self, fade: float):
        self._fade = fade; self.update()

    def _recalc_height(self):
        body_w = max(self.width() - 28, 180)
        fm = QFontMetrics(QFont("Courier New", 9))
        display = self._text + ("|" if self._active and self._cursor_on else "")
        h = fm.boundingRect(0, 0, body_w, 800, Qt.TextFlag.TextWordWrap, display).height()
        self.setFixedHeight(max(48, h + 30))

    def resizeEvent(self, e):
        super().resizeEvent(e); self._recalc_height()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W, H = self.width(), self.height()
        badge, accent, _ = _LOG_TAG_META.get(self._tag, _LOG_TAG_META["sys"])

        rect = QRectF(1, 1, W - 2, H - 2)
        glow_active = time.time() < self._glow_until
        if glow_active or self._active:
            draw_glow_stroke(p, rect, accent, C.RADIUS - 2, 3)

        glass_panel(p, rect, C.RADIUS - 2, accent if (self._active or glow_active) else C.BORDER, 70)

        # Left accent bar
        p.setPen(Qt.PenStyle.NoPen)
        bar_col = qcol(accent, int(220 * self._fade))
        p.setBrush(QBrush(bar_col))
        p.drawRoundedRect(QRectF(4, 6, 3, H - 12), 1, 1)

        # Badge
        p.setFont(QFont("Courier New", 7, QFont.Weight.Bold))
        p.setPen(QPen(qcol(accent, int(255 * self._fade)), 1))
        p.drawText(QRectF(12, 6, 56, 14), Qt.AlignmentFlag.AlignLeft, badge)

        # Timestamp
        p.setFont(QFont("Courier New", 7))
        p.setPen(QPen(qcol(C.TEXT_DIM, int(200 * self._fade)), 1))
        p.drawText(QRectF(W - 72, 6, 64, 14), Qt.AlignmentFlag.AlignRight, self._ts)

        # Body text
        body = self._text + ("|" if self._active and self._cursor_on else "")
        p.setFont(QFont("Courier New", 9))
        text_col = qcol(C.WHITE if self._tag == "you" else accent, int(230 * self._fade))
        p.setPen(QPen(text_col, 1))
        p.drawText(
            QRectF(12, 22, W - 20, H - 26),
            Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap,
            body,
        )


# ── Log widget ────────────────────────────────────────────────────────────────
class LogWidget(QWidget):
    _sig = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._queue: list[str] = []
        self._typing  = False
        self._text    = ""
        self._pos     = 0
        self._tag     = "sys"
        self._rows:       list[_LogEntryRow]  = []
        self._active_row: _LogEntryRow | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet(f"""
            QScrollArea {{
                background: transparent;
                border: none;
            }}
            QScrollBar:vertical {{
                background: #0a0615;
                width: 6px;
                border: none;
            }}
            QScrollBar::handle:vertical {{
                background: {C.BORDER_B};
                border-radius: 3px;
                min-height: 20px;
            }}
        """)

        self._container = QWidget()
        self._container.setStyleSheet("background: transparent;")
        self._layout = QVBoxLayout(self._container)
        self._layout.setContentsMargins(2, 2, 2, 2)
        self._layout.setSpacing(6)
        self._layout.addStretch()
        self._scroll.setWidget(self._container)
        outer.addWidget(self._scroll)

        self._tmr = QTimer(self)
        self._tmr.timeout.connect(self._step)
        self._sig.connect(self._enqueue)

        self._cursor_tmr = QTimer(self)
        self._cursor_tmr.timeout.connect(self._blink_cursor)
        self._cursor_tmr.start(480)

        self._glow_tmr = QTimer(self)
        self._glow_tmr.timeout.connect(self._tick_glow)
        self._glow_tmr.start(50)

    def append_log(self, text: str):
        self._sig.emit(text)

    def _enqueue(self, text: str):
        self._queue.append(text)
        if not self._typing:
            self._next()

    def _blink_cursor(self):
        if self._active_row and self._active_row._active:
            self._active_row._cursor_on = not self._active_row._cursor_on
            self._active_row.update()

    def _tick_glow(self):
        now = time.time()
        for row in self._rows:
            if row._glow_until > now or row._active:
                row.update()

    def _trim_rows(self):
        while len(self._rows) > C.LOG_MAX_ENTRIES:
            old = self._rows.pop(0)
            self._layout.removeWidget(old)
            old.deleteLater()
        total = len(self._rows)
        for i, row in enumerate(self._rows):
            row.set_fade(0.40 + 0.60 * (i + 1) / max(total, 1))

    def _scroll_bottom(self):
        QTimer.singleShot(10, lambda: self._scroll.verticalScrollBar().setValue(
            self._scroll.verticalScrollBar().maximum()
        ))

    def _next(self):
        if not self._queue:
            self._typing = False; return
        self._typing = True
        raw = self._queue.pop(0)
        self._tag, self._text = _parse_log_tag(raw)
        self._pos = 0
        row = _LogEntryRow(self._tag, time.strftime("%H:%M:%S"))
        row.set_active(True)
        self._rows.append(row)
        self._layout.insertWidget(max(0, self._layout.count() - 1), row)
        self._active_row = row
        self._trim_rows()
        self._scroll_bottom()
        self._tmr.start(6)

    def _step(self):
        if not self._active_row:
            self._typing = False; return
        if self._pos < len(self._text):
            self._active_row.set_text(self._text[: self._pos + 1])
            self._pos += 1
            self._scroll_bottom()
        else:
            self._tmr.stop()
            self._active_row.finish()
            self._active_row = None
            self._scroll_bottom()
            QTimer.singleShot(20, self._next)


# ── File drop zone ────────────────────────────────────────────────────────────
_FILE_ICONS = {
    "image":   ("🖼", "#c084fc"), "video":   ("🎬", "#e879f9"),
    "audio":   ("🎵", "#a855f7"), "pdf":     ("📄", "#f87171"),
    "word":    ("📝", "#60a5fa"), "excel":   ("📊", "#4ade80"),
    "code":    ("💻", "#fbbf24"), "archive": ("📦", "#fb923c"),
    "pptx":    ("📊", "#f97316"), "text":    ("📃", "#94a3b8"),
    "data":    ("🔧", "#c4b5fd"), "unknown": ("📎", "#6b7280"),
}
_EXT_TO_CAT = {
    **dict.fromkeys(["jpg","jpeg","png","gif","webp","bmp","tiff","svg","ico"],  "image"),
    **dict.fromkeys(["mp4","avi","mov","mkv","wmv","flv","webm","m4v"],          "video"),
    **dict.fromkeys(["mp3","wav","ogg","m4a","aac","flac","wma","opus"],         "audio"),
    **dict.fromkeys(["pdf"],                                                      "pdf"),
    **dict.fromkeys(["doc","docx"],                                               "word"),
    **dict.fromkeys(["xls","xlsx","ods"],                                         "excel"),
    **dict.fromkeys(["ppt","pptx"],                                               "pptx"),
    **dict.fromkeys(["py","js","ts","jsx","tsx","html","css","java","c","cpp",
                     "cs","go","rs","rb","php","swift","kt","sh","sql","lua"],    "code"),
    **dict.fromkeys(["zip","rar","tar","gz","7z","bz2","xz"],                    "archive"),
    **dict.fromkeys(["txt","md","rst","log"],                                     "text"),
    **dict.fromkeys(["csv","tsv","json","xml"],                                   "data"),
}

def _file_category(path: Path) -> str:
    return _EXT_TO_CAT.get(path.suffix.lower().lstrip("."), "unknown")

def _fmt_size(size: int) -> str:
    if   size < 1024:    return f"{size} B"
    elif size < 1024**2: return f"{size/1024:.1f} KB"
    elif size < 1024**3: return f"{size/1024**2:.1f} MB"
    else:                return f"{size/1024**3:.1f} GB"


class _DropCanvas(QWidget):
    def __init__(self, zone, parent=None):
        super().__init__(parent)
        self._z = zone

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        z    = self._z
        W, H = self.width(), self.height()
        pad  = 6
        rect = QRectF(pad, pad, W - pad*2, H - pad*2)
        glass_panel(p, rect, C.RADIUS, C.BORDER_A, 80)

        if z._drag_over:
            draw_glow_stroke(p, rect, C.PRI_BRIGHT, C.RADIUS, 5)
            border_col = qcol(C.PRI_BRIGHT, 255)
        elif z._current_file:
            border_col = qcol(C.GREEN, 200)
        elif z._hovering:
            border_col = qcol(C.BORDER_B, 200)
        else:
            border_col = qcol(C.BORDER_A, 140)

        pen = QPen(border_col, 1.8, Qt.PenStyle.DashLine)
        pen.setDashOffset(z._dash_offset)
        p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect, C.RADIUS, C.RADIUS)

        if z._current_file:       self._paint_file(p, W, H)
        elif z._drag_over:        self._paint_drag_over(p, W, H)
        else:                     self._paint_idle(p, W, H, z._hovering)

    def _paint_idle(self, p, W, H, hover):
        cx, cy = W / 2, H / 2
        col = qcol(C.PRI_DIM if not hover else C.PRI)
        p.setPen(QPen(col, 2)); p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawLine(QPointF(cx, cy - 14), QPointF(cx, cy + 4))
        p.drawLine(QPointF(cx - 8, cy - 6), QPointF(cx, cy - 14))
        p.drawLine(QPointF(cx + 8, cy - 6), QPointF(cx, cy - 14))
        p.drawLine(QPointF(cx - 14, cy + 4), QPointF(cx + 14, cy + 4))
        p.setFont(QFont("Courier New", 8))
        p.setPen(QPen(qcol(C.PRI_DIM if not hover else C.TEXT_MED), 1))
        p.drawText(QRectF(0, cy + 8, W, 16), Qt.AlignmentFlag.AlignCenter,
                   "Drop file here  or  Click to Browse")
        p.setFont(QFont("Courier New", 7))
        p.setPen(QPen(qcol(C.TEXT_DIM, 160), 1))
        p.drawText(QRectF(0, cy + 24, W, 14), Qt.AlignmentFlag.AlignCenter,
                   "Images · Video · Audio · PDF · Docs · Code · Data")

    def _paint_drag_over(self, p, W, H):
        cx, cy = W / 2, H / 2
        p.setFont(QFont("Courier New", 20))
        p.setPen(QPen(qcol(C.PRI_BRIGHT), 1))
        p.drawText(QRectF(0, cy - 24, W, 32), Qt.AlignmentFlag.AlignCenter, "⬇")
        p.setFont(QFont("Courier New", 8, QFont.Weight.Bold))
        p.setPen(QPen(qcol(C.PRI), 1))
        p.drawText(QRectF(0, cy + 12, W, 16), Qt.AlignmentFlag.AlignCenter, "Release to load")

    def _paint_file(self, p, W, H):
        path = Path(self._z._current_file)
        cat  = _file_category(path)
        icon, icon_col = _FILE_ICONS.get(cat, _FILE_ICONS["unknown"])
        size_str = _fmt_size(path.stat().st_size)
        ext_str  = path.suffix.upper().lstrip(".") or "FILE"

        bx, bw = 10, 60
        p.setFont(QFont("Segoe UI Emoji", 22) if _OS == "Windows" else QFont("Arial", 22))
        p.setPen(QPen(qcol(icon_col), 1))
        p.drawText(QRectF(bx, 0, bw, H), Qt.AlignmentFlag.AlignCenter, icon)

        tx = bx + bw + 6; tw = W - tx - 38
        p.setFont(QFont("Courier New", 8, QFont.Weight.Bold))
        p.setPen(QPen(qcol(C.WHITE), 1))
        name = path.name if len(path.name) <= 34 else path.name[:31] + "..."
        p.drawText(QRectF(tx, H*0.18, tw, 16),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name)
        p.setFont(QFont("Courier New", 7))
        p.setPen(QPen(qcol(C.TEXT_MED), 1))
        p.drawText(QRectF(tx, H*0.18 + 18, tw, 14),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   f"{ext_str}  ·  {size_str}")
        p.setFont(QFont("Courier New", 6))
        p.setPen(QPen(qcol(C.TEXT_DIM, 160), 1))
        par = str(path.parent)
        if len(par) > 42: par = "…" + par[-41:]
        p.drawText(QRectF(tx, H*0.18 + 34, tw, 12),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, par)
        p.setFont(QFont("Courier New", 9, QFont.Weight.Bold))
        p.setPen(QPen(qcol(C.RED, 180), 1))
        p.drawText(QRectF(W - 34, 0, 28, H), Qt.AlignmentFlag.AlignCenter, "✕")

    def mousePressEvent(self, e):
        z = self._z
        if z._current_file and e.pos().x() > self.width() - 34:
            z.clear_file()
        else:
            z.mousePressEvent(e)


class FileDropZone(QWidget):
    file_selected = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(100)
        self._current_file: str | None = None
        self._hovering  = False
        self._drag_over = False
        self._dash_offset = 0.0
        self._anim_tmr = QTimer(self)
        self._anim_tmr.timeout.connect(self._animate)
        self._anim_tmr.start(40)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._canvas = _DropCanvas(self)
        layout.addWidget(self._canvas)

    def _animate(self):
        self._dash_offset = (self._dash_offset + 0.8) % 20
        self._canvas.update()

    def dragEnterEvent(self, e: QDragEnterEvent):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self._drag_over = True; self._canvas.update()

    def dragLeaveEvent(self, e):
        self._drag_over = False; self._canvas.update()

    def dropEvent(self, e: QDropEvent):
        self._drag_over = False
        urls = e.mimeData().urls()
        if urls:
            path = urls[0].toLocalFile()
            if Path(path).is_file():
                self._set_file(path)
        self._canvas.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._browse()

    def enterEvent(self, e):
        self._hovering = True; self._canvas.update()

    def leaveEvent(self, e):
        self._hovering = False; self._canvas.update()

    def current_file(self) -> str | None:
        return self._current_file

    def clear_file(self):
        self._current_file = None; self._canvas.update()

    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select a file for JARVIS", str(Path.home()),
            "All Files (*.*);;"
            "Images (*.jpg *.jpeg *.png *.gif *.webp *.bmp *.svg);;"
            "Documents (*.pdf *.docx *.txt *.md *.pptx);;"
            "Data (*.csv *.xlsx *.json *.xml);;"
            "Code (*.py *.js *.ts *.html *.css *.java *.cpp *.go);;"
            "Audio (*.mp3 *.wav *.ogg *.m4a *.aac *.flac);;"
            "Video (*.mp4 *.avi *.mov *.mkv *.wmv *.webm);;"
            "Archives (*.zip *.rar *.tar *.gz *.7z)",
        )
        if path:
            self._set_file(path)

    def _set_file(self, path: str):
        self._current_file = path
        self._canvas.update()
        self.file_selected.emit(path)


# ── Setup overlay ─────────────────────────────────────────────────────────────
class SetupOverlay(QWidget):
    done = pyqtSignal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"""
            SetupOverlay {{
                background: rgba(10, 4, 22, 245);
                border: 1px solid {C.BORDER_B};
                border-radius: {C.RADIUS + 2}px;
            }}
        """)

        detected = {"darwin": "mac", "windows": "windows"}.get(_OS.lower(), "linux")
        self._sel_os = detected

        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 28, 36, 28)
        layout.setSpacing(12)

        def _lbl(txt, font_size=9, bold=False, color=C.PRI,
                 align=Qt.AlignmentFlag.AlignCenter):
            w = QLabel(txt)
            w.setAlignment(align)
            w.setFont(QFont("Courier New", font_size,
                            QFont.Weight.Bold if bold else QFont.Weight.Normal))
            w.setStyleSheet(f"color: {color}; background: transparent;")
            return w

        title = _lbl("JARVIS INITIALIZATION", 14, True)
        title.setStyleSheet(f"""
            color: {C.PRI_BRIGHT};
            background: transparent;
            letter-spacing: 3px;
        """)
        layout.addWidget(title)
        layout.addWidget(_lbl("Configure J.A.R.V.I.S. before first boot.", 9, color=C.TEXT_DIM))
        layout.addSpacing(4)

        sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"color: {C.BORDER_A};"); layout.addWidget(sep)

        layout.addWidget(_lbl("GEMINI API KEY", 8, color=C.TEXT_DIM,
                               align=Qt.AlignmentFlag.AlignLeft))
        self._key_input = QLineEdit()
        self._key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self._key_input.setPlaceholderText("AIza…")
        self._key_input.setFont(QFont("Courier New", 10))
        self._key_input.setFixedHeight(34)
        self._key_input.setStyleSheet(input_style_purple())
        layout.addWidget(self._key_input)
        layout.addSpacing(8)

        sep2 = QFrame(); sep2.setFrameShape(QFrame.Shape.HLine)
        sep2.setStyleSheet(f"color: {C.BORDER_A};"); layout.addWidget(sep2)

        layout.addWidget(_lbl("OPERATING SYSTEM", 8, color=C.TEXT_DIM,
                               align=Qt.AlignmentFlag.AlignLeft))
        det_name = {"windows": "Windows", "mac": "macOS", "linux": "Linux"}[detected]
        layout.addWidget(_lbl(f"Auto-detected: {det_name}", 8, color=C.ACC2,
                               align=Qt.AlignmentFlag.AlignLeft))

        os_row = QHBoxLayout(); os_row.setSpacing(8)
        self._os_btns: dict[str, QPushButton] = {}
        for key, label in [("windows","⊞  Windows"),("mac","  macOS"),("linux","🐧  Linux")]:
            btn = QPushButton(label)
            btn.setFont(QFont("Courier New", 9, QFont.Weight.Bold))
            btn.setFixedHeight(36)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _, k=key: self._sel(k))
            os_row.addWidget(btn)
            self._os_btns[key] = btn
        layout.addLayout(os_row)
        self._sel(detected)
        layout.addSpacing(12)

        init_btn = QPushButton("⚡  ACTIVATE JARVIS CORE")
        init_btn.setFont(QFont("Courier New", 10, QFont.Weight.Bold))
        init_btn.setFixedHeight(42)
        init_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        init_btn.setStyleSheet(f"""
            QPushButton {{
                background: {C.PRI_DIM};
                color: {C.WHITE};
                border: 1px solid {C.PRI};
                border-radius: {C.RADIUS - 2}px;
                letter-spacing: 2px;
            }}
            QPushButton:hover {{
                background: {C.BORDER_B};
                border: 1px solid {C.PRI_BRIGHT};
            }}
        """)
        init_btn.clicked.connect(self._submit)
        layout.addWidget(init_btn)

    def _sel(self, key: str):
        self._sel_os = key
        pal = {
            "windows": (C.PRI,   C.PRI_GHO),
            "mac":     (C.ACC2,  "#1a0a30"),
            "linux":   (C.GREEN, "#001a0d"),
        }
        for k, btn in self._os_btns.items():
            if k == key:
                fg, bg = pal[k]
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background: {bg}; color: {fg};
                        border: 1px solid {fg}; border-radius: 4px;
                    }}
                """)
            else:
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background: #0d0820; color: {C.TEXT_DIM};
                        border: 1px solid {C.BORDER}; border-radius: 4px;
                    }}
                    QPushButton:hover {{ color: {C.TEXT_MED}; border: 1px solid {C.BORDER_B}; }}
                """)

    def _submit(self):
        key = self._key_input.text().strip()
        if not key:
            self._key_input.setStyleSheet(
                self._key_input.styleSheet() +
                f" QLineEdit {{ border: 1px solid {C.RED}; }}"
            )
            return
        self.done.emit(key, self._sel_os)


# ── Glassmorphism panel widget ────────────────────────────────────────────────
class GlassCard(QWidget):
    """A widget that paints a glassmorphism background."""

    def __init__(self, border: str = C.BORDER_A, bg_alpha: int = 90,
                 radius: float = C.RADIUS, parent=None):
        super().__init__(parent)
        self._border   = border
        self._bg_alpha = bg_alpha
        self._radius   = radius
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        glass_panel(p, QRectF(self.rect()).adjusted(1, 1, -1, -1),
                    self._radius, self._border, self._bg_alpha)


# ── Main window ───────────────────────────────────────────────────────────────
class MainWindow(QMainWindow):
    _log_sig   = pyqtSignal(str)
    _state_sig = pyqtSignal(str)

    def __init__(self, face_path: str):
        super().__init__()
        self.setWindowTitle("J.A.R.V.I.S — MARK XXXIX")
        self.setMinimumSize(_MIN_W, _MIN_H)
        self.resize(_DEFAULT_W, _DEFAULT_H)

        screen = QApplication.primaryScreen().availableGeometry()
        self.move(
            (screen.width()  - _DEFAULT_W) // 2,
            (screen.height() - _DEFAULT_H) // 2,
        )

        self.on_text_command:  object       = None
        self._muted            = False
        self._current_file: str | None = None

        central = QWidget()
        central.setStyleSheet(f"background: {C.BG};")
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_header())

        body = QHBoxLayout()
        body.setContentsMargins(8, 8, 8, 8)
        body.setSpacing(8)

        self._left_panel = self._build_left_panel()
        body.addWidget(self._left_panel, stretch=0)

        self.hud = OrbCanvas(face_path)
        self.hud.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        body.addWidget(self.hud, stretch=5)

        self._right_panel = self._build_right_panel()
        body.addWidget(self._right_panel, stretch=0)

        root.addLayout(body, stretch=1)
        root.addWidget(self._build_footer())

        # Timers
        self._clock_tmr = QTimer(self)
        self._clock_tmr.timeout.connect(self._tick_clock)
        self._clock_tmr.start(1000)
        self._tick_clock()

        self._metric_tmr = QTimer(self)
        self._metric_tmr.timeout.connect(self._update_metrics)
        self._metric_tmr.start(2000)
        self._update_metrics()

        self._log_sig.connect(self._log.append_log)
        self._state_sig.connect(self._apply_state)

        self._overlay: SetupOverlay | None = None
        self._ready = self._check_config()
        if not self._ready:
            self._show_setup()

        sc_mute = QShortcut(QKeySequence("F4"), self)
        sc_mute.activated.connect(self._toggle_mute)
        sc_full = QShortcut(QKeySequence("F11"), self)
        sc_full.activated.connect(self._toggle_fullscreen)

        self._mute_pulse_on = True
        self._mute_pulse_tmr = QTimer(self)
        self._mute_pulse_tmr.timeout.connect(self._pulse_mute_btn)
        self._mute_pulse_tmr.start(600)

    def _pulse_mute_btn(self):
        if not self._muted:
            self._mute_pulse_on = not self._mute_pulse_on
            self._style_mute_btn(pulse=self._mute_pulse_on)

    def _status_style(self, state: str) -> tuple[str, str]:
        mapping = {
            "LISTENING":  (C.GREEN,    "#0b221a"),
            "SPEAKING":   (C.PRI,      C.PRI_GHO),
            "THINKING":   (C.ACC2,     "#1a0a30"),
            "PROCESSING": (C.ACC2,     "#1a0a30"),
            "MUTED":      (C.MUTED_C,  "#2d0818"),
        }
        return mapping.get(state, (C.PRI_DIM, C.PANEL2))

    def _update_status_pill(self, state: str):
        if not hasattr(self, "_status_pill"):
            return
        fg, bg = self._status_style(state)
        self._status_pill.setText(state)
        self._status_pill.setStyleSheet(
            f"color: {fg}; background: {bg}; border: 1px solid {fg};"
            f"border-radius: {C.RADIUS - 4}px; padding: 2px 10px;"
        )

    def _toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._overlay and self._overlay.isVisible():
            ow, oh = 480, 400
            cw = self.centralWidget()
            self._overlay.setGeometry(
                (cw.width()  - ow) // 2,
                (cw.height() - oh) // 2,
                ow, oh,
            )

    def _update_metrics(self):
        snap = _metrics.snapshot()
        cpu = snap["cpu"]
        self._bar_cpu.set_value(cpu, f"{cpu:.0f}%")
        mem = snap["mem"]
        self._bar_mem.set_value(mem, f"{mem:.0f}%")
        net = snap["net"]
        net_str = f"{net*1024:.0f}KB/s" if net < 1.0 else f"{net:.1f}MB/s"
        self._bar_net.set_value(min(100, net*10), net_str)
        gpu = snap["gpu"]
        self._bar_gpu.set_value(gpu if gpu >= 0 else 0,
                                f"{gpu:.0f}%" if gpu >= 0 else "N/A")
        tmp = snap["tmp"]
        self._bar_tmp.set_value(min(100, (tmp/100)*100) if tmp >= 0 else 0,
                                f"{tmp:.0f}°C" if tmp >= 0 else "N/A")
        try:
            elapsed = time.time() - psutil.boot_time()
            h, m = int(elapsed//3600), int((elapsed%3600)//60)
            self._uptime_lbl.setText(f"UP  {h:02d}:{m:02d}")
        except Exception:
            self._uptime_lbl.setText("UP  --:--")
        try:
            self._proc_lbl.setText(f"PROC  {len(psutil.pids())}")
        except Exception:
            self._proc_lbl.setText("PROC  --")

    # ── Header ─────────────────────────────────────────────────────────────
    def _build_header(self) -> QWidget:
        w = QWidget()
        w.setFixedHeight(70)
        w.setStyleSheet(f"""
            background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
                stop:0 #0f0520, stop:1 {C.DARK});
            border-bottom: 1px solid {C.BORDER_B};
        """)
        lay = QHBoxLayout(w)
        lay.setContentsMargins(20, 0, 20, 0)

        def _badge(txt, color=C.TEXT_MED, bold=False):
            l = QLabel(txt)
            l.setFont(QFont("Courier New", 9,
                            QFont.Weight.Bold if bold else QFont.Weight.Normal))
            l.setStyleSheet(f"color: {color}; background: transparent;")
            return l

        lay.addWidget(_badge("MARK XXXIX // COMMAND CORE", C.PRI_DIM))
        lay.addSpacing(12)

        self._status_pill = QLabel("INITIALISING")
        self._status_pill.setFont(QFont("Courier New", 8, QFont.Weight.Bold))
        self._status_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._update_status_pill("INITIALISING")
        lay.addWidget(self._status_pill)

        lay.addStretch()

        mid = QVBoxLayout(); mid.setSpacing(2)
        title = QLabel("J.A.R.V.I.S")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setFont(QFont("Courier New", 20, QFont.Weight.Bold))
        title.setStyleSheet(f"""
            color: {C.PRI_BRIGHT};
            background: transparent;
            letter-spacing: 4px;
        """)
        mid.addWidget(title)
        sub = QLabel("Quinton AI  ·  Mark XXXIX  ·  Neural Command Intelligence")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setFont(QFont("Courier New", 7))
        sub.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
        mid.addWidget(sub)
        lay.addLayout(mid)
        lay.addStretch()

        right_col = QVBoxLayout(); right_col.setSpacing(2)
        self._clock_lbl = QLabel("00:00:00")
        self._clock_lbl.setFont(QFont("Courier New", 15, QFont.Weight.Bold))
        self._clock_lbl.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        self._clock_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
        right_col.addWidget(self._clock_lbl)
        self._date_lbl = QLabel("")
        self._date_lbl.setFont(QFont("Courier New", 7))
        self._date_lbl.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
        self._date_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
        right_col.addWidget(self._date_lbl)
        lay.addLayout(right_col)
        return w

    def _tick_clock(self):
        self._clock_lbl.setText(time.strftime("%H:%M:%S"))
        self._date_lbl.setText(time.strftime("%a %d %b %Y"))

    # ── Left panel ──────────────────────────────────────────────────────────
    def _build_left_panel(self) -> QWidget:
        w = QWidget()
        w.setFixedWidth(_LEFT_W)
        w.setStyleSheet(f"""
            background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                stop:0 #08051a, stop:1 {C.DARK});
            border-right: 1px solid {C.BORDER_A};
        """)
        lay = QVBoxLayout(w)
        lay.setContentsMargins(10, 14, 10, 14)
        lay.setSpacing(8)

        # Header
        hdr = QLabel("◈  SYSTEM TELEMETRY")
        hdr.setFont(QFont("Courier New", 8, QFont.Weight.Bold))
        hdr.setStyleSheet(f"""
            color: {C.PRI};
            background: transparent;
            border-bottom: 1px solid {C.BORDER_A};
            padding-bottom: 6px;
            letter-spacing: 2px;
        """)
        lay.addWidget(hdr)
        lay.addSpacing(2)

        # Metric bars
        self._bar_cpu = MetricBar("CPU",  C.PRI)
        self._bar_mem = MetricBar("MEM",  C.ACC2)
        self._bar_net = MetricBar("NET",  C.GREEN)
        self._bar_gpu = MetricBar("GPU",  "#f0abfc")
        self._bar_tmp = MetricBar("TMP",  C.RED)
        for bar in [self._bar_cpu, self._bar_mem, self._bar_net,
                    self._bar_gpu, self._bar_tmp]:
            lay.addWidget(bar)

        lay.addSpacing(6)

        # Info panel
        info = GlassCard(C.BORDER_A, 80, C.RADIUS)
        ip_lay = QVBoxLayout(info)
        ip_lay.setContentsMargins(10, 8, 10, 8)
        ip_lay.setSpacing(4)

        self._uptime_lbl = QLabel("UP  --:--")
        self._uptime_lbl.setFont(QFont("Courier New", 8, QFont.Weight.Bold))
        self._uptime_lbl.setStyleSheet(f"color: {C.GREEN}; background: transparent; border: none;")
        ip_lay.addWidget(self._uptime_lbl)

        self._proc_lbl = QLabel("PROC  --")
        self._proc_lbl.setFont(QFont("Courier New", 8))
        self._proc_lbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent; border: none;")
        ip_lay.addWidget(self._proc_lbl)

        os_name = {"Windows":"WIN","Darwin":"macOS","Linux":"LINUX"}.get(_OS, _OS.upper())
        os_lbl = QLabel(f"OS  {os_name}")
        os_lbl.setFont(QFont("Courier New", 8))
        os_lbl.setStyleSheet(f"color: {C.ACC2}; background: transparent; border: none;")
        ip_lay.addWidget(os_lbl)
        lay.addWidget(info)

        lay.addStretch()

        # Status badges
        for txt, col in [
            ("AI CORE\nACTIVE",   C.GREEN),
            ("SEC\nCLEARED",      C.PRI),
            ("PROTOCOL\nXXXIX",   C.TEXT_DIM),
        ]:
            card = GlassCard(col, 70, C.RADIUS - 2)
            card_lay = QVBoxLayout(card)
            card_lay.setContentsMargins(6, 6, 6, 6)
            lbl = QLabel(txt)
            lbl.setFont(QFont("Courier New", 7, QFont.Weight.Bold))
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setStyleSheet(f"color: {col}; background: transparent; border: none;")
            card_lay.addWidget(lbl)
            lay.addWidget(card)

        return w

    # ── Right panel ─────────────────────────────────────────────────────────
    def _build_right_panel(self) -> QWidget:
        w = QWidget()
        w.setFixedWidth(_RIGHT_W)
        w.setStyleSheet(f"""
            background: qlineargradient(x1:1,y1:0,x2:0,y2:0,
                stop:0 #08051a, stop:1 {C.DARK});
            border-left: 1px solid {C.BORDER_A};
        """)
        lay = QVBoxLayout(w)
        lay.setContentsMargins(10, 12, 10, 12)
        lay.setSpacing(8)

        def _sec(txt):
            l = QLabel(f"◈  {txt}")
            l.setFont(QFont("Courier New", 8, QFont.Weight.Bold))
            l.setStyleSheet(f"""
                color: {C.PRI};
                background: transparent;
                letter-spacing: 2px;
                padding-bottom: 2px;
            """)
            return l

        # Activity log
        lay.addWidget(_sec("ACTIVITY LOG"))
        log_card = GlassCard(C.BORDER_A, 85, C.RADIUS)
        log_lay = QVBoxLayout(log_card)
        log_lay.setContentsMargins(6, 6, 6, 6)
        self._log = LogWidget()
        log_lay.addWidget(self._log)
        lay.addWidget(log_card, stretch=1)

        sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"color: {C.BORDER}; margin: 2px 0;")
        lay.addWidget(sep)

        # File upload
        lay.addWidget(_sec("FILE UPLOAD"))
        drop_card = GlassCard(C.BORDER_B, 80, C.RADIUS)
        drop_lay = QVBoxLayout(drop_card)
        drop_lay.setContentsMargins(4, 4, 4, 4)
        self._drop_zone = FileDropZone()
        self._drop_zone.file_selected.connect(self._on_file_selected)
        drop_lay.addWidget(self._drop_zone)
        lay.addWidget(drop_card)

        self._file_hint = QLabel("No file loaded — drop or click above to upload")
        self._file_hint.setFont(QFont("Courier New", 7))
        self._file_hint.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent;")
        self._file_hint.setWordWrap(True)
        lay.addWidget(self._file_hint)

        sep2 = QFrame(); sep2.setFrameShape(QFrame.Shape.HLine)
        sep2.setStyleSheet(f"color: {C.BORDER}; margin: 2px 0;")
        lay.addWidget(sep2)

        # Command input
        lay.addWidget(_sec("COMMAND INPUT"))
        cmd_card = GlassCard(C.BORDER_A, 85, C.RADIUS)
        cmd_lay = QVBoxLayout(cmd_card)
        cmd_lay.setContentsMargins(8, 8, 8, 8)
        cmd_lay.addLayout(self._build_input_row())
        lay.addWidget(cmd_card)

        # Mute button
        self._mute_btn = QPushButton("● MICROPHONE ACTIVE")
        self._mute_btn.setFixedHeight(36)
        self._mute_btn.setFont(QFont("Courier New", 8, QFont.Weight.Bold))
        self._mute_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._mute_btn.clicked.connect(self._toggle_mute)
        self._style_mute_btn()
        lay.addWidget(self._mute_btn)

        # Fullscreen button
        fs_btn = QPushButton("⛶  FULLSCREEN  [F11]")
        fs_btn.setFixedHeight(30)
        fs_btn.setFont(QFont("Courier New", 7))
        fs_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        fs_btn.setStyleSheet(button_style_purple("neutral"))
        fs_btn.clicked.connect(self._toggle_fullscreen)
        lay.addWidget(fs_btn)

        return w

    def _build_input_row(self) -> QHBoxLayout:
        row = QHBoxLayout(); row.setSpacing(6)
        self._input = QLineEdit()
        self._input.setPlaceholderText("Type a command or question…")
        self._input.setFont(QFont("Courier New", 9))
        self._input.setFixedHeight(36)
        self._input.setStyleSheet(input_style_purple())
        self._input.returnPressed.connect(self._send)
        row.addWidget(self._input)

        send = QPushButton("▸")
        send.setFixedSize(36, 36)
        send.setFont(QFont("Courier New", 12, QFont.Weight.Bold))
        send.setCursor(Qt.CursorShape.PointingHandCursor)
        send.setStyleSheet(f"""
            QPushButton {{
                background: {C.PRI_DIM};
                color: {C.WHITE};
                border: 1px solid {C.PRI};
                border-radius: {C.RADIUS - 3}px;
            }}
            QPushButton:hover {{
                background: {C.BORDER_B};
                border: 1px solid {C.PRI_BRIGHT};
            }}
        """)
        send.clicked.connect(self._send)
        row.addWidget(send)
        return row

    # ── Footer ──────────────────────────────────────────────────────────────
    def _build_footer(self) -> QWidget:
        w = QWidget()
        w.setFixedHeight(28)
        w.setStyleSheet(f"""
            background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
                stop:0 {C.DARK}, stop:1 #08051a);
            border-top: 1px solid {C.BORDER_A};
        """)
        lay = QHBoxLayout(w); lay.setContentsMargins(16, 0, 16, 0)

        def _fl(txt, color=C.TEXT_DIM):
            l = QLabel(txt)
            l.setFont(QFont("Courier New", 8))
            l.setStyleSheet(f"color: {color}; background: transparent;")
            return l

        lay.addWidget(_fl("[F4] Mute  ·  [F11] Fullscreen  ·  Real-time Voice"))
        lay.addStretch()
        lay.addWidget(_fl("Quinton Industries  ·  MARK XXXIX  ·  CLASSIFIED", C.PRI_DIM))
        lay.addStretch()
        lay.addWidget(_fl("© QUINTON", C.BORDER_B))
        return w

    # ── Event handlers ──────────────────────────────────────────────────────
    def _on_file_selected(self, path: str):
        self._current_file = path
        p    = Path(path)
        cat  = _file_category(p)
        icon, _ = _FILE_ICONS.get(cat, _FILE_ICONS["unknown"])
        size = _fmt_size(p.stat().st_size)
        self._file_hint.setText(
            f"{icon}  {p.name}  ·  {size}  ·  Tell JARVIS what to do with it"
        )
        self._log.append_log(f"FILE: {p.name} ({size}) loaded")
        if self.on_text_command:
            msg = (
                f"[FILE_UPLOADED] path={path} | name={p.name} | "
                f"type={p.suffix.lstrip('.')} | size={size} | "
                f"Briefly tell the user you can see the file '{p.name}' "
                f"({size}) has been uploaded and ask what they'd like to do with it."
            )
            threading.Thread(target=self.on_text_command, args=(msg,), daemon=True).start()

    def _toggle_mute(self):
        self._muted = not self._muted
        self.hud.muted = self._muted
        self._style_mute_btn()
        if self._muted:
            self._apply_state("MUTED")
            self._log.append_log("SYS: Microphone muted.")
        else:
            self._apply_state("LISTENING")
            self._log.append_log("SYS: Microphone active.")

    def _style_mute_btn(self, pulse: bool = False):
        if self._muted:
            self._mute_btn.setText("⊘ MICROPHONE MUTED")
            self._mute_btn.setStyleSheet(button_style_purple("danger"))
        else:
            self._mute_btn.setText("● MICROPHONE ACTIVE")
            self._mute_btn.setStyleSheet(button_style_purple("success", pulse=pulse))

    def _send(self):
        txt = self._input.text().strip()
        if not txt: return
        self._input.clear()
        self._log.append_log(f"You: {txt}")
        if self.on_text_command:
            threading.Thread(target=self.on_text_command, args=(txt,), daemon=True).start()

    def _apply_state(self, state: str):
        self.hud.state    = state
        self.hud.speaking = (state == "SPEAKING")
        self._update_status_pill(state)

    def _check_config(self) -> bool:
        if not API_FILE.exists(): return False
        try:
            d = json.loads(API_FILE.read_text(encoding="utf-8"))
            return bool(d.get("gemini_api_key")) and bool(d.get("os_system"))
        except Exception:
            return False

    def _show_setup(self):
        ov = SetupOverlay(self.centralWidget())
        cw = self.centralWidget()
        ow, oh = 480, 400
        ov.setGeometry(
            (cw.width()  - ow) // 2,
            (cw.height() - oh) // 2,
            ow, oh,
        )
        ov.done.connect(self._on_setup_done)
        ov.show()
        self._overlay = ov

    def _on_setup_done(self, key: str, os_name: str):
        os.makedirs(CONFIG_DIR, exist_ok=True)
        API_FILE.write_text(
            json.dumps({"gemini_api_key": key, "os_system": os_name}, indent=4),
            encoding="utf-8",
        )
        self._ready = True
        if self._overlay:
            self._overlay.hide()
            self._overlay = None
        self._apply_state("LISTENING")
        self._log.append_log(f"SYS: Initialised. OS={os_name.upper()}. JARVIS online.")


# ── Root shim ─────────────────────────────────────────────────────────────────
class _RootShim:
    def __init__(self, app: QApplication):
        self._app = app
    def mainloop(self):
        self._app.exec()
    def protocol(self, *_):
        pass


# ── Public JarvisUI API ───────────────────────────────────────────────────────
class JarvisUI:
    def __init__(self, face_path: str, size=None):
        self._app = QApplication.instance() or QApplication(sys.argv)
        self._app.setStyle("Fusion")
        self._win = MainWindow(face_path)
        self._win.show()
        self.root = _RootShim(self._app)

    @property
    def muted(self) -> bool:
        return self._win._muted

    @muted.setter
    def muted(self, v: bool):
        if v != self._win._muted:
            self._win._toggle_mute()

    @property
    def current_file(self) -> str | None:
        return self._win._drop_zone.current_file()

    @property
    def on_text_command(self):
        return self._win.on_text_command

    @on_text_command.setter
    def on_text_command(self, cb):
        self._win.on_text_command = cb

    def set_state(self, state: str):
        self._win._state_sig.emit(state)

    def write_log(self, text: str):
        self._win._log_sig.emit(text)

    def wait_for_api_key(self):
        while not self._win._ready:
            time.sleep(0.1)

    def start_speaking(self):
        self.set_state("SPEAKING")

    def stop_speaking(self):
        if not self.muted:
            self.set_state("LISTENING")
