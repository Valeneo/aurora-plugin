#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Dhairya Katala. Aurora Plugin is free software under the GNU GPL v3; see LICENSE.
"""Aurora Plugin: a dark, Apple TV-style front end on the VLC engine (libvlc)."""
import os, sys, time

if sys.platform.startswith("linux"):
    os.environ["QT_QPA_PLATFORM"] = "xcb"  # libvlc 3 embeds into an X11 window (Wayland sessions use XWayland)

import vlc
from PyQt6.QtCore import Qt, QEvent, QTimer, QRectF, QPointF, pyqtSignal
from PyQt6.QtGui import (QColor, QPainter, QPen, QPainterPath, QRegion, QFont,
                         QCursor, QBrush, QPolygonF)
from PyQt6.QtWidgets import (QApplication, QDialog, QPushButton, QWidget, QFrame, QLabel, QHBoxLayout,
                             QVBoxLayout, QAbstractButton, QFileDialog, QMenu)

BAR = QColor(10, 10, 11)
WHITE = QColor(255, 255, 255)
SOFT = QColor(229, 229, 234)
DIM = QColor(152, 152, 159)
TRACK = QColor(72, 72, 78)


def fmt(ms):
    s = max(0, int(ms // 1000))
    h, r = divmod(s, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


class Slider(QWidget):
    """Thin Apple-style slider with a filled progress portion."""
    moved = pyqtSignal(float)

    def __init__(self, height=22, parent=None):
        super().__init__(parent)
        self.setFixedHeight(height)
        self.setMouseTracking(True)
        self.value, self.hover, self.drag = 0.0, False, False

    def setValue(self, v):
        if not self.drag:
            self.value = min(1.0, max(0.0, v))
            self.update()

    def _set_from(self, x):
        self.value = min(1.0, max(0.0, (x - 7) / max(1, self.width() - 14)))
        self.moved.emit(self.value)
        self.update()

    def mousePressEvent(self, e):
        self.drag = True
        self._set_from(e.position().x())

    def mouseMoveEvent(self, e):
        if self.drag:
            self._set_from(e.position().x())

    def mouseReleaseEvent(self, e):
        self.drag = False

    def enterEvent(self, e):
        self.hover = True; self.update()

    def leaveEvent(self, e):
        self.hover = False; self.update()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        th = 6 if (self.hover or self.drag) else 4
        x0, x1, cy = 7, w - 7, h / 2
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(TRACK); p.drawRoundedRect(QRectF(x0, cy - th / 2, x1 - x0, th), th / 2, th / 2)
        fx = x0 + (x1 - x0) * self.value
        p.setBrush(WHITE); p.drawRoundedRect(QRectF(x0, cy - th / 2, max(th, fx - x0), th), th / 2, th / 2)
        if self.hover or self.drag:
            p.drawEllipse(QPointF(fx, cy), 7, 7)


class Icon(QAbstractButton):
    def __init__(self, kind, size=34, parent=None):
        super().__init__(parent)
        self.kind, self.s = kind, size
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.flag = False
        self.setMouseTracking(True)

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = DIM if self.isDown() else (WHITE if self.underMouse() else SOFT)
        p.scale(self.s / 44, self.s / 44)
        pen = QPen(col, 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen); p.setBrush(col)
        k = self.kind
        if k == "play":
            p.drawPolygon(QPolygonF([QPointF(15, 9), QPointF(15, 35), QPointF(35, 22)]))
        elif k == "pause":
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(QRectF(12, 9, 8, 26), 2.5, 2.5)
            p.drawRoundedRect(QRectF(25, 9, 8, 26), 2.5, 2.5)
        elif k in ("back", "fwd"):
            if k == "fwd":
                p.translate(44, 0); p.scale(-1, 1)
            p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(col, 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(QRectF(10, 11, 24, 24), 110 * 16, -310 * 16)
            p.setBrush(col); p.setPen(Qt.PenStyle.NoPen)
            p.drawPolygon(QPolygonF([QPointF(13, 11.5), QPointF(19.5, 6.5), QPointF(19.5, 16.5)]))
            p.resetTransform(); p.scale(self.s / 44, self.s / 44)
            f = QFont(); f.setBold(True); f.setPixelSize(11); p.setFont(f); p.setPen(col)
            p.drawText(QRectF(10, 11, 24, 24), Qt.AlignmentFlag.AlignCenter, "10")
        elif k in ("vol", "mute"):
            p.setPen(Qt.PenStyle.NoPen)
            p.drawPolygon(QPolygonF([QPointF(8, 17), QPointF(15, 17), QPointF(23, 9), QPointF(23, 35), QPointF(15, 27), QPointF(8, 27)]))
            p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(col, 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            if k == "vol":
                p.drawArc(QRectF(17, 15, 14, 14), -50 * 16, 100 * 16)
                p.drawArc(QRectF(13, 9, 26, 26), -50 * 16, 100 * 16)
            else:
                p.drawLine(QPointF(29, 16), QPointF(38, 28)); p.drawLine(QPointF(38, 16), QPointF(29, 28))
        elif k in ("full", "unfull"):
            p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(col, 2.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            d = 7 if k == "full" else 5
            for cx, cy, sx, sy in ((10, 10, 1, 1), (34, 10, -1, 1), (10, 34, 1, -1), (34, 34, -1, -1)):
                if k == "full":
                    p.drawPolyline(QPolygonF([QPointF(cx, cy + d * sy), QPointF(cx, cy), QPointF(cx + d * sx, cy)]))
                else:
                    ix, iy = cx + 6 * sx, cy + 6 * sy
                    p.drawPolyline(QPolygonF([QPointF(ix, iy - d * sy), QPointF(ix, iy), QPointF(ix - d * sx, iy)]))
        elif k == "library":
            p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(col, 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            for x, y in ((9, 9), (25, 9), (9, 25), (25, 25)):
                p.drawRoundedRect(QRectF(x, y, 10, 10), 2.5, 2.5)
        elif k == "gear":
            import math
            p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(col, 2.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawEllipse(QPointF(22, 22), 8.5, 8.5); p.drawEllipse(QPointF(22, 22), 3.2, 3.2)
            for i in range(8):
                a = math.radians(i * 45)
                p.drawLine(QPointF(22 + 11.5 * math.cos(a), 22 + 11.5 * math.sin(a)), QPointF(22 + 14.5 * math.cos(a), 22 + 14.5 * math.sin(a)))
        elif k == "tracks":
            p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(col, 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawRoundedRect(QRectF(7, 11, 30, 22), 6, 6)
            p.drawLine(QPointF(13, 20), QPointF(21, 20)); p.drawLine(QPointF(25, 20), QPointF(31, 20))
            p.drawLine(QPointF(13, 26), QPointF(18, 26)); p.drawLine(QPointF(22, 26), QPointF(31, 26))


class Surface(QFrame):
    """Native X11 window libvlc renders into."""
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
        self.setStyleSheet("background:#000")


class ControlBar(QWidget):
    def __init__(self, app_win):
        super().__init__(app_win)
        self.w = app_win
        self.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
        self.setMouseTracking(True)
        self.setStyleSheet(f"background:{BAR.name()};")
        lab = "color:#98989f;background:transparent;font-size:12px;"
        self.t1, self.t2 = QLabel("0:00"), QLabel("-0:00")
        self.t1.setStyleSheet(lab); self.t2.setStyleSheet(lab)
        self.t1.setFixedWidth(58); self.t2.setFixedWidth(58)
        self.t2.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.seek = Slider(22)
        top = QHBoxLayout(); top.setSpacing(8)
        top.addWidget(self.t1); top.addWidget(self.seek, 1); top.addWidget(self.t2)

        self.title = QLabel("")
        self.title.setStyleSheet("color:#e5e5ea;background:transparent;font-size:13px;font-weight:600;")
        self.b_back, self.b_play, self.b_fwd = Icon("back", 36), Icon("play", 46), Icon("fwd", 36)
        self.b_gear, self.b_tracks, self.b_vol, self.b_full = Icon("gear", 30), Icon("tracks", 30), Icon("vol", 30), Icon("full", 30)
        self.vol = Slider(22); self.vol.setFixedWidth(96); self.vol.value = 1.0
        self.b_lib = Icon("library", 30)
        left = QHBoxLayout(); left.addWidget(self.b_lib); left.addSpacing(8); left.addWidget(self.title, 1)
        mid = QHBoxLayout(); mid.setSpacing(14)
        for b in (self.b_back, self.b_play, self.b_fwd): mid.addWidget(b)
        right = QHBoxLayout(); right.setSpacing(8); right.addStretch(1)
        for b in (self.b_gear, self.b_tracks, self.b_vol): right.addWidget(b)
        right.addWidget(self.vol); right.addSpacing(6); right.addWidget(self.b_full)
        row = QHBoxLayout()
        row.addLayout(left, 1); row.addLayout(mid, 0); row.addLayout(right, 1)

        lay = QVBoxLayout(self); lay.setContentsMargins(28, 10, 28, 10); lay.setSpacing(2)
        lay.addLayout(top); lay.addLayout(row)

    def mouseMoveEvent(self, e):
        self.w.poke()


class Banner(QWidget):
    """Top banner offering to resume, like VLC's 'continue playback' bar."""
    def __init__(self, player):
        super().__init__(player)
        self.pl, self._pos = player, 0
        self.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
        self.setStyleSheet("background:#1c1c1e;")
        self.text = QLabel(""); self.text.setStyleSheet("color:#f2f2f7;background:transparent;font-size:14px;font-weight:600;")
        go, no = QPushButton("Resume"), QPushButton("Start over")
        x = QPushButton("✕")
        base = "QPushButton{background:#2c2c2e;color:#f2f2f7;border:none;border-radius:8px;padding:8px 18px;font-size:13px;} QPushButton:hover{background:#3a3a3c;}"
        go.setStyleSheet(base + "QPushButton{background:#f2f2f7;color:#0b0b0c;font-weight:600;} QPushButton:hover{background:#fff;}")
        no.setStyleSheet(base); x.setStyleSheet(base + "QPushButton{padding:8px 12px;background:transparent;color:#98989f;}")
        go.clicked.connect(self.resume); no.clicked.connect(self.hide); x.clicked.connect(self.hide)
        lay = QHBoxLayout(self); lay.setContentsMargins(24, 8, 16, 8); lay.setSpacing(10)
        lay.addWidget(self.text); lay.addStretch(1); lay.addWidget(go); lay.addWidget(no); lay.addWidget(x)
        self.timer = QTimer(self, singleShot=True); self.timer.timeout.connect(self.hide)
        self.hide()

    def resume(self):
        self.pl.mp.set_time(int(self._pos)); self.hide(); self.pl.setFocus()


class Player(QWidget):
    def __init__(self, path=None, store=None):
        super().__init__()
        self.store, self.cur, self._save_t, self.lib, self.from_lib = store, None, 0, None, False
        self.setWindowTitle("Aurora")
        self.resize(1100, 660); self.setMinimumSize(640, 400)
        self.setStyleSheet("background:#000;")
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)

        from settings import Prefs
        self.prefs = Prefs(); self._applied = False
        self.inst = vlc.Instance(*self.prefs.instance_args(), *os.environ.get("AURORA_VLC_ARGS", "").split())
        self.mp = self.inst.media_player_new()
        self.surface = Surface(self)
        self.bar = ControlBar(self)
        self.banner = Banner(self)
        self._lib_size = None
        if path is None and store is not None:  # no file given: open on the library, in this same window
            self.ensure_lib(); self.resize(1280, 780)
        self.last_mouse = QCursor.pos()
        self.idle = QTimer(self, singleShot=True, interval=2800); self.idle.timeout.connect(self.hide_bar)
        self.poll = QTimer(self, interval=150); self.poll.timeout.connect(self.tick); self.poll.start()

        b = self.bar
        b.b_play.clicked.connect(self.toggle)
        b.b_back.clicked.connect(lambda: self.jump(-10))
        b.b_fwd.clicked.connect(lambda: self.jump(10))
        b.b_full.clicked.connect(self.fullscreen)
        b.b_vol.clicked.connect(self.mute)
        b.b_tracks.clicked.connect(self.track_menu)
        b.b_gear.clicked.connect(self.settings)
        b.seek.moved.connect(lambda v: self.mp.set_position(v))
        b.vol.moved.connect(lambda v: (self.mp.audio_set_volume(int(v * 100)), self.prefs.set("volume", int(v * 100))))
        b.b_lib.clicked.connect(self.show_library)
        self.show()
        self.layout_children()
        if self.lib:
            self.bar.hide(); self.lib.show(); self.lib.raise_()
        QApplication.processEvents()
        self._path = path
        self._fitted = False
        QTimer.singleShot(300, self.start_video)  # X window must exist server-side before libvlc embeds in it

    def start_video(self):
        wid = int(self.surface.winId())
        if sys.platform.startswith("win"): self.mp.set_hwnd(wid)
        elif sys.platform == "darwin": self.mp.set_nsobject(wid)
        else: self.mp.set_xwindow(wid)
        self.mp.video_set_mouse_input(False); self.mp.video_set_key_input(False)
        if self._path:
            self.open(self._path)
        elif not self.lib:
            self.open_dialog()

    # ---- media
    def open(self, path):
        if self.lib and self.lib.isVisible():  # opened by drop or the O key while browsing
            self.lib.hide(); self.from_lib = True; self._lib_size = self.size()
        self.cur = path
        media = self.inst.media_new_path(path)
        media.add_option(":avcodec-hw=" + self.prefs.hw_mode())  # the instance option alone does not switch it
        prog = self.store.progress(path) if self.store else None
        mode = self.prefs["resume"]
        start = prog[0] if (prog and mode == "always") else 0
        self.banner.hide()
        if prog and mode == "ask":
            self.show_banner(prog)  # VLC-style banner at the top: playback starts, one click resumes
        if self.store: self.store.touch(path)
        if start:
            media.add_option(f":start-time={max(0, start / 1000 - 3):.1f}")  # resume where you left off
        self._applied = False
        self.mp.set_media(media)
        self.mp.play()
        name = os.path.splitext(os.path.basename(path))[0]
        self.bar.title.setText(name); self.setWindowTitle(name + " · Aurora")
        self.poke()

    def play_from_library(self, path):
        self._lib_size = self.size()
        self.lib.hide(); self.from_lib = True; self._fitted = False
        self.open(path); self.setFocus()

    def ensure_lib(self):
        if self.lib is None and self.store is not None:
            from library import Library
            self.lib = Library(self.store, self)
            self.lib.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
            self.lib.play.connect(self.play_from_library)
            self.lib.hide(); self.layout_children()
        return self.lib

    def show_library(self):
        if not self.ensure_lib(): return
        self.from_lib = True
        if self.store and self.cur:
            if self.mp.get_state() == vlc.State.Ended: self.store.mark(self.cur, True)  # time is unreliable after the end
            else: self.store.set_progress(self.cur, self.mp.get_time(), self.mp.get_length())
        self.mp.stop(); self.cur = None
        if self.isFullScreen(): self.showNormal()
        if getattr(self, "_lib_size", None): self.resize(self._lib_size)
        self.bar.hide(); self.banner.hide(); self.lib.refresh_progress(); self.lib.show(); self.lib.raise_()
        self.setWindowTitle("Aurora"); self.unsetCursor(); self.surface.unsetCursor()

    def show_banner(self, prog):
        bn = self.banner
        bn.text.setText(f"Continue from {fmt(prog[0])} of {fmt(prog[1])}?")
        bn._pos = prog[0]
        self.layout_children(); bn.show(); bn.raise_(); bn.timer.start(14000)

    def settings(self):
        from settings import SettingsDialog
        SettingsDialog(self).exec()

    def open_dialog(self):
        f, _ = QFileDialog.getOpenFileName(self, "Open video", os.path.expanduser("~/Videos"))
        if f: self.open(f)

    def toggle(self):
        if self.mp.get_state() == vlc.State.Ended:
            self.mp.stop(); self.mp.play()
        else:
            self.mp.pause()
        self.poke()

    def jump(self, s):
        self.mp.set_time(max(0, self.mp.get_time() + s * 1000)); self.poke()

    def mute(self):
        self.mp.audio_toggle_mute(); self.poke()

    def volume(self, d):
        v = min(120, max(0, self.mp.audio_get_volume() + d))
        self.mp.audio_set_volume(v); self.prefs.set("volume", v); self.bar.vol.setValue(min(1.0, v / 100)); self.poke()

    def track_menu(self):
        m = QMenu(self)
        m.setStyleSheet("QMenu{background:#2c2c2e;color:#f2f2f7;border:1px solid #3a3a3c;padding:6px;border-radius:8px;}"
                        "QMenu::item{padding:6px 22px;border-radius:5px;}QMenu::item:selected{background:#48484a;}"
                        "QMenu::separator{height:1px;background:#3a3a3c;margin:5px 8px;}")
        def section(title, items, cur, setter):
            h = m.addAction(title); h.setEnabled(False)
            for tid, name in items or []:
                a = m.addAction(("✓  " if tid == cur else "     ") + (name.decode() if isinstance(name, bytes) else str(name)))
                a.triggered.connect(lambda _=False, t=tid: setter(t))
            m.addSeparator()
        section("Audio", self.mp.audio_get_track_description(), self.mp.audio_get_track(), self.mp.audio_set_track)
        section("Subtitles", self.mp.video_get_spu_description(), self.mp.video_get_spu(), self.mp.video_set_spu)
        for r in (0.5, 0.75, 1.0, 1.25, 1.5, 2.0):
            a = m.addAction(("✓  " if abs(self.mp.get_rate() - r) < 0.01 else "     ") + f"Speed {r:g}×")
            a.triggered.connect(lambda _=False, rr=r: self.mp.set_rate(rr))
        m.exec(self.bar.b_tracks.mapToGlobal(self.bar.b_tracks.rect().topLeft()) - QPointF(0, 0).toPoint())

    # ---- window
    def fullscreen(self):
        now = time.monotonic()
        if now - getattr(self, "_fs_t", 0) < 0.8:  # a double-click or key repeat must not toggle twice
            return
        self._fs_t = now
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()
        self.bar.b_full.kind = "unfull" if self.isFullScreen() else "full"
        self.poke()

    def layout_children(self):
        w, h = self.width(), self.height()
        self.surface.setGeometry(0, 0, w, h)
        if self.lib: self.lib.setGeometry(0, 0, w, h)
        self.banner.setGeometry(0, 0, w, 56)
        bh = 92
        self.bar.setGeometry(0, h - bh, w, bh)
        self.bar.raise_()

    def resizeEvent(self, e):
        self.layout_children()

    def poke(self):
        if self.lib and self.lib.isVisible():
            return
        if not self.bar.isVisible():  # re-showing/raising a native window every mouse move makes X flicker
            self.bar.show(); self.bar.raise_()
            self.surface.unsetCursor(); self.unsetCursor(); self.nudge()
        if self.mp.is_playing() and not self.bar.underMouse():
            self.idle.start()

    def nudge(self):
        """Hiding or showing a window over the video exposes it; make the engine redraw the current picture."""
        if getattr(self, "_nudge_pending", False): return
        self._nudge_pending = True
        def go():
            self._nudge_pending = False
            if self.mp.is_playing(): return  # new frames keep arriving; only a paused picture needs a redraw
            try:  # re-setting the same value is a no-op, so change the aspect and restore it to rebuild the display
                a = self.prefs["aspect"] or None
                self.mp.video_set_aspect_ratio("1:1" if a != "1:1" else "16:9"); self.mp.video_set_aspect_ratio(a)
            except Exception: pass
        QTimer.singleShot(40, go)

    def changeEvent(self, e):
        if e.type() == QEvent.Type.WindowStateChange:  # the window manager can change it too
            self.bar.b_full.kind = "unfull" if self.isFullScreen() else "full"; self.bar.b_full.update()
        if e.type() in (QEvent.Type.ActivationChange, QEvent.Type.WindowStateChange) and self.cur:
            self.nudge()
        super().changeEvent(e)

    def hide_bar(self):
        if self.mp.is_playing() and not self.bar.underMouse() and not self.bar.seek.drag:
            self.bar.hide(); self.surface.setCursor(Qt.CursorShape.BlankCursor)
            self.setCursor(Qt.CursorShape.BlankCursor); self.nudge()

    def tick(self):
        pos = QCursor.pos()
        if pos != self.last_mouse:  # the video surface eats mouse events, so watch the pointer
            self.last_mouse = pos
            if self.frameGeometry().contains(pos):
                self.poke()
        if not self._fitted and not self.isFullScreen():
            vw, vh = self.mp.video_get_size(0)
            if vw and vh:
                self._fitted = True
                a = self.screen().availableGeometry()
                k = min(a.width() * 0.86 / vw, a.height() * 0.86 / vh, 1.0)
                w, h = max(640, int(vw * k)), max(400, int(vh * k))
                self.resize(w, h)
                self.move(a.x() + (a.width() - w) // 2, a.y() + (a.height() - h) // 2)
        if not self._applied and self.mp.is_playing() and self.mp.get_time() > 0:
            self._applied = True
            from settings import apply_prefs
            apply_prefs(self.mp, self.prefs)
            self.mp.audio_set_volume(int(self.prefs["volume"])); self.bar.vol.setValue(min(1.0, self.prefs["volume"] / 100))
        if self.from_lib and self.cur and self.mp.get_state() == vlc.State.Ended:
            self.show_library(); return
        if self.lib and self.lib.isVisible():
            return
        b = self.bar
        L, T = self.mp.get_length(), self.mp.get_time()
        if self.store and self.cur and L > 0 and time.monotonic() - self._save_t > 5:
            self._save_t = time.monotonic(); self.store.set_progress(self.cur, T, L)
        if L > 0:
            b.seek.setValue(T / L)
            b.t1.setText(fmt(T)); b.t2.setText("-" + fmt(L - T))
        b.b_play.kind = "pause" if self.mp.is_playing() else "play"
        b.b_vol.kind = "mute" if self.mp.audio_get_mute() else "vol"
        for x in (b.b_play, b.b_vol, b.b_full): x.update()
        if not self.mp.is_playing() and not b.isVisible():
            self.poke()

    # ---- input
    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key.Key_Space: self.toggle()
        elif k == Qt.Key.Key_F: self.fullscreen()
        elif k == Qt.Key.Key_Escape and self.isFullScreen(): self.fullscreen()
        elif k == Qt.Key.Key_Escape and self.from_lib: self.show_library()
        elif k == Qt.Key.Key_Left: self.jump(-10)
        elif k == Qt.Key.Key_Right: self.jump(10)
        elif k == Qt.Key.Key_Up: self.volume(5)
        elif k == Qt.Key.Key_Down: self.volume(-5)
        elif k == Qt.Key.Key_M: self.mute()
        elif k == Qt.Key.Key_O: self.open_dialog()
        elif k == Qt.Key.Key_Comma: self.settings()
        else: super().keyPressEvent(e)

    def mouseDoubleClickEvent(self, e):
        self.fullscreen()

    def mousePressEvent(self, e):
        self.setFocus(); self.poke()

    def wheelEvent(self, e):
        self.volume(5 if e.angleDelta().y() > 0 else -5)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls(): e.acceptProposedAction()

    def dropEvent(self, e):
        u = e.mimeData().urls()
        if u: self.open(u[0].toLocalFile())

    def closeEvent(self, e):
        if self.store and self.cur:
            self.store.set_progress(self.cur, self.mp.get_time(), self.mp.get_length())
        self.mp.stop(); e.accept()


def main():
    sys.excepthook = lambda *a: sys.__excepthook__(*a)  # PyQt aborts the app on an unhandled slot error; log it instead
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    f = QFont("Inter"); f.setPixelSize(13); app.setFont(f)
    from library import Store
    store = Store()
    arg = sys.argv[1] if len(sys.argv) > 1 else None
    if arg and arg.startswith("file://"):  # desktop launches pass file URLs
        from urllib.parse import unquote, urlparse
        arg = unquote(urlparse(arg).path)
    win = Player(arg, store)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
