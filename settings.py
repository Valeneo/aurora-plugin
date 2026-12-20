# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Dhairya Katala. Aurora Plugin is free software under the GNU GPL v3; see LICENSE.
"""Aurora preferences + a settings dialog that exposes VLC's engine options."""
import os, sys, json, shlex
import vlc
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QDialog, QTabWidget, QWidget, QFormLayout, QVBoxLayout, QHBoxLayout, QComboBox,
                             QSlider, QSpinBox, QCheckBox, QLabel, QPushButton, QLineEdit, QFileDialog, QPlainTextEdit)

PATH = os.path.expanduser("~/.config/aurora/settings.json")
DEFAULTS = {"resume": "ask", "hwdec": True, "extra": "", "aspect": "", "deinterlace": "off",
            "brightness": 1.0, "contrast": 1.0, "saturation": 1.0, "gamma": 1.0, "hue": 0,
            "device": "", "stereo": 0, "eq": -1, "volume": 100, "vout": "auto"}


class Prefs:
    def __init__(self):
        self.d = dict(DEFAULTS)
        try:
            with open(PATH) as f:
                self.d.update(json.load(f))
        except Exception:
            pass

    def __getitem__(self, k): return self.d[k]

    def set(self, k, v):
        self.d[k] = v
        os.makedirs(os.path.dirname(PATH), exist_ok=True)
        with open(PATH, "w") as f:
            json.dump(self.d, f, indent=1)

    def hw_mode(self):
        """GPU decoder for this OS: VA-API on Linux, whatever VLC picks (DXVA2/D3D11, VideoToolbox) elsewhere."""
        if not self.d["hwdec"]: return "none"
        return "vaapi" if sys.platform.startswith("linux") else "any"

    def instance_args(self):
        a = ["--no-video-title-show", "--no-osd", "--no-spdif",
             "--avcodec-hw=" + self.hw_mode(),
             "--file-caching=3000"]  # big remuxes read from disk: a deeper buffer avoids stutter
        if self.d.get("vout") == "x11": a.append("--vout=xcb_x11")
        elif self.d.get("vout") == "gl": a.append("--vout=gl")
        a += shlex.split(self.d["extra"])
        return a


ASPECTS = [("Default", ""), ("16:9", "16:9"), ("4:3", "4:3"), ("21:9", "21:9"), ("16:10", "16:10"), ("1:1", "1:1"), ("2.35:1", "235:100")]
DEINT = ["off", "blend", "bob", "discard", "linear", "mean", "yadif", "yadif2x", "x", "phosphor", "ivtc"]
STEREO = [("Default", 0), ("Stereo", 1), ("Reverse stereo", 2), ("Left only", 3), ("Right only", 4), ("Dolby surround", 5)]
ADJ = {"contrast": (vlc.VideoAdjustOption.Contrast, 0.0, 2.0), "brightness": (vlc.VideoAdjustOption.Brightness, 0.0, 2.0),
       "saturation": (vlc.VideoAdjustOption.Saturation, 0.0, 3.0), "gamma": (vlc.VideoAdjustOption.Gamma, 0.01, 10.0)}


def apply_prefs(mp, prefs):
    """Push saved settings into a media player (call once playback has started)."""
    try:
        mp.video_set_aspect_ratio(prefs["aspect"] or None)
        d = prefs["deinterlace"]
        mp.video_set_deinterlace(None if d == "off" else d)
        mp.video_set_adjust_int(vlc.VideoAdjustOption.Enable, 1)
        for k, (opt, lo, hi) in ADJ.items():
            mp.video_set_adjust_float(opt, float(prefs[k]))
        mp.video_set_adjust_float(vlc.VideoAdjustOption.Hue, float(prefs["hue"]))  # hue is a float in libvlc 3; the int setter is ignored
        if prefs["device"]:
            mp.audio_output_device_set(None, prefs["device"])
        if prefs["stereo"]:
            mp.audio_set_channel(prefs["stereo"])
        if prefs["eq"] >= 0:
            mp.set_equalizer(vlc.AudioEqualizer(prefs["eq"]))
    except Exception as e:  # never let a setting kill playback
        print("apply_prefs:", e)


def audio_devices(mp):
    out = []
    try:
        d = mp.audio_output_device_enum()
        while d:
            d = d.contents
            out.append((d.device.decode() if d.device else "", d.description.decode() if d.description else ""))
            d = d.next
    except Exception:
        pass
    return out


class SettingsDialog(QDialog):
    def __init__(self, player):
        super().__init__(player)
        self.p, self.mp, self.pr = player, player.mp, player.prefs
        self.setWindowTitle("Aurora · Settings"); self.resize(560, 480)
        self.setStyleSheet("""
            QWidget{background:#161618;color:#f2f2f7;font-size:13px;}
            QTabWidget::pane{border:1px solid #2c2c2e;border-radius:8px;}
            QTabBar::tab{background:#1c1c1e;padding:8px 16px;margin-right:2px;border-radius:6px;} QTabBar::tab:selected{background:#2c2c2e;}
            QComboBox,QLineEdit,QSpinBox,QPlainTextEdit{background:#1c1c1e;border:1px solid #2c2c2e;border-radius:6px;padding:5px 8px;}
            QPushButton{background:#2c2c2e;border:none;border-radius:6px;padding:7px 14px;} QPushButton:hover{background:#3a3a3c;}
            QLabel.note{color:#98989f;}
        """)
        tabs = QTabWidget()
        tabs.addTab(self._video(), "Video"); tabs.addTab(self._audio(), "Audio")
        tabs.addTab(self._subs(), "Subtitles"); tabs.addTab(self._play(), "Playback"); tabs.addTab(self._adv(), "Advanced")
        close = QPushButton("Done"); close.clicked.connect(self.accept)
        lay = QVBoxLayout(self); lay.addWidget(tabs, 1)
        row = QHBoxLayout(); row.addStretch(1); row.addWidget(close); lay.addLayout(row)

    def _form(self):
        w = QWidget(); f = QFormLayout(w); f.setContentsMargins(18, 18, 18, 18); f.setSpacing(12); return w, f

    def _slider(self, key, lo, hi, scale=100):
        s = QSlider(Qt.Orientation.Horizontal); s.setRange(int(lo * scale), int(hi * scale))
        s.setValue(int(self.pr[key] * scale))
        def ch(v):
            self.pr.set(key, v / scale)
            if key == "hue":
                self.mp.video_set_adjust_float(vlc.VideoAdjustOption.Hue, float(v / scale))
            else:
                self.mp.video_set_adjust_int(vlc.VideoAdjustOption.Enable, 1)
                self.mp.video_set_adjust_float(ADJ[key][0], v / scale)
        s.valueChanged.connect(ch); return s

    def _video(self):
        w, f = self._form()
        a = QComboBox(); [a.addItem(n, v) for n, v in ASPECTS]
        a.setCurrentIndex(max(0, a.findData(self.pr["aspect"])))
        a.currentIndexChanged.connect(lambda: (self.pr.set("aspect", a.currentData()), self.mp.video_set_aspect_ratio(a.currentData() or None)))
        d = QComboBox(); d.addItems(DEINT); d.setCurrentText(self.pr["deinterlace"])
        d.currentTextChanged.connect(lambda t: (self.pr.set("deinterlace", t), self.mp.video_set_deinterlace(None if t == "off" else t)))
        f.addRow("Aspect ratio", a); f.addRow("Deinterlace", d)
        f.addRow("Brightness", self._slider("brightness", 0, 2)); f.addRow("Contrast", self._slider("contrast", 0, 2))
        f.addRow("Saturation", self._slider("saturation", 0, 3)); f.addRow("Gamma", self._slider("gamma", 0.01, 4))
        f.addRow("Hue", self._slider("hue", -180, 180, 1))
        reset = QPushButton("Reset picture"); reset.clicked.connect(self._reset_pic); f.addRow("", reset)
        return w

    def _reset_pic(self):
        for k, v in (("brightness", 1.0), ("contrast", 1.0), ("saturation", 1.0), ("gamma", 1.0), ("hue", 0)):
            self.pr.set(k, v)
        apply_prefs(self.mp, self.pr)

    def _audio(self):
        w, f = self._form()
        dev = QComboBox(); dev.addItem("System default", "")
        for did, desc in audio_devices(self.mp): dev.addItem(desc or did, did)
        dev.setCurrentIndex(max(0, dev.findData(self.pr["device"])))
        dev.currentIndexChanged.connect(lambda: (self.pr.set("device", dev.currentData()), self.mp.audio_output_device_set(None, dev.currentData()) if dev.currentData() else None))
        st = QComboBox(); [st.addItem(n, v) for n, v in STEREO]; st.setCurrentIndex(max(0, st.findData(self.pr["stereo"])))
        st.currentIndexChanged.connect(lambda: (self.pr.set("stereo", st.currentData()), self.mp.audio_set_channel(st.currentData() or 1)))
        eq = QComboBox(); eq.addItem("Off", -1)
        for i in range(vlc.libvlc_audio_equalizer_get_preset_count()):
            eq.addItem(vlc.libvlc_audio_equalizer_get_preset_name(i).decode(), i)
        eq.setCurrentIndex(max(0, eq.findData(self.pr["eq"])))
        eq.currentIndexChanged.connect(lambda: (self.pr.set("eq", eq.currentData()),
                                                self.mp.set_equalizer(vlc.AudioEqualizer(eq.currentData()) if eq.currentData() >= 0 else None)))
        dl = QSpinBox(); dl.setRange(-10000, 10000); dl.setSuffix(" ms"); dl.setValue(self.mp.audio_get_delay() // 1000)
        dl.valueChanged.connect(lambda v: self.mp.audio_set_delay(v * 1000))
        f.addRow("Output device", dev); f.addRow("Stereo mode", st); f.addRow("Equalizer", eq); f.addRow("Audio delay", dl)
        return w

    def _subs(self):
        w, f = self._form()
        b = QPushButton("Load subtitle file…")
        def load():
            p, _ = QFileDialog.getOpenFileName(self, "Subtitle file", os.path.dirname(self.p.cur or os.path.expanduser("~")),
                                               "Subtitles (*.srt *.ass *.ssa *.sub *.vtt)")
            if p: self.mp.video_set_subtitle_file(p)
        b.clicked.connect(load)
        dl = QSpinBox(); dl.setRange(-30000, 30000); dl.setSuffix(" ms"); dl.setValue(self.mp.video_get_spu_delay() // 1000)
        dl.valueChanged.connect(lambda v: self.mp.video_set_spu_delay(v * 1000))
        f.addRow("External subtitles", b); f.addRow("Subtitle delay", dl)
        n = QLabel("Pick the active subtitle track from the subtitles button in the control bar."); n.setWordWrap(True); n.setProperty("class", "note")
        f.addRow("", n)
        return w

    def _play(self):
        w, f = self._form()
        r = QComboBox(); [r.addItem(n, v) for n, v in (("Ask me", "ask"), ("Always resume", "always"), ("Always start over", "never"))]
        r.setCurrentIndex(max(0, r.findData(self.pr["resume"])))
        r.currentIndexChanged.connect(lambda: self.pr.set("resume", r.currentData()))
        sp = QComboBox()
        for x in (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 3.0): sp.addItem(f"{x:g}×", x)
        sp.setCurrentIndex(max(0, sp.findData(round(self.mp.get_rate(), 2))))
        sp.currentIndexChanged.connect(lambda: self.mp.set_rate(sp.currentData()))
        snap = QPushButton("Save a snapshot to ~/Pictures")
        def shot():
            os.makedirs(os.path.expanduser("~/Pictures"), exist_ok=True)
            self.mp.video_take_snapshot(0, os.path.expanduser("~/Pictures/aurora-snapshot.png"), 0, 0)
        snap.clicked.connect(shot)
        f.addRow("When a title has a resume point", r); f.addRow("Speed", sp); f.addRow("", snap)
        return w

    def _adv(self):
        w, f = self._form()
        hw = QCheckBox("Hardware decoding on the GPU"); hw.setChecked(self.pr["hwdec"])
        hw.toggled.connect(lambda v: self.pr.set("hwdec", v))
        vo = QComboBox(); [vo.addItem(n, v) for n, v in (("Automatic", "auto"), ("OpenGL", "gl"), ("X11 (software, steadier on some setups)", "x11"))]
        vo.setCurrentIndex(max(0, vo.findData(self.pr["vout"]))); vo.currentIndexChanged.connect(lambda: self.pr.set("vout", vo.currentData()))
        f.addRow("Video output (needs restart)", vo)
        ex = QPlainTextEdit(self.pr["extra"]); ex.setFixedHeight(80)
        ex.setPlaceholderText("--network-caching=3000 --freetype-rel-fontsize=16 …")
        ex.textChanged.connect(lambda: self.pr.set("extra", ex.toPlainText().strip()))
        n = QLabel("Extra options are any VLC command-line options (run `vlc -H` to list them all). "
                   "Extra options apply the next time Aurora starts; hardware decoding applies to the next video opened."); n.setWordWrap(True); n.setProperty("class", "note")
        f.addRow(hw); f.addRow("Extra VLC options", ex); f.addRow(n)
        return w
