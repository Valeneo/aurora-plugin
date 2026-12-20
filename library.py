# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Dhairya Katala. Aurora Plugin is free software under the GNU GPL v3; see LICENSE.
"""Aurora library: watched folders -> classified titles -> a Netflix-style browser (movies, shows, collections, clips, bonus)."""
import os, re, json, math, hashlib, subprocess, threading, collections
from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal, QSize, QRectF, QUrl
from PyQt6.QtGui import QPixmap, QIcon, QPainter, QColor, QPainterPath, QDesktopServices
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem, QLineEdit, QPushButton,
                             QLabel, QFileDialog, QApplication, QMenu, QListView, QScrollArea, QInputDialog, QFrame)

from classify import classify, group_key, folder_title

CFG = os.path.expanduser("~/.config/aurora/library.json")
CACHE = os.path.expanduser("~/.cache/aurora")
THUMBS = os.path.join(CACHE, "thumbs")
META = os.path.join(CACHE, "meta.json")
EXT = {".mkv", ".mp4", ".avi", ".mov", ".webm", ".m4v", ".ts", ".wmv", ".flv", ".mpg", ".mpeg"}
CARD_W, CARD_H = 250, 141
KINDS = ["movie", "episode", "extra", "clip"]


# ---------------------------------------------------------------- state
class Store:
    def __init__(self):
        self.d = {"folders": [], "progress": {}, "watched": {}, "recent": [], "overrides": {}}
        try:
            with open(CFG) as f:
                self.d.update(json.load(f))
        except Exception:
            pass

    def save(self):
        os.makedirs(os.path.dirname(CFG), exist_ok=True)
        with open(CFG, "w") as f:
            json.dump(self.d, f, indent=1)

    @property
    def folders(self): return self.d["folders"]

    def progress(self, path): return self.d["progress"].get(path)
    def watched(self, path): return path in self.d["watched"]

    def touch(self, path):
        r = self.d["recent"]
        if path in r: r.remove(path)
        r.insert(0, path); del r[200:]
        self.save()

    def set_progress(self, path, pos, length):
        if length <= 0 or pos < 5000:
            return
        if pos > length * 0.95:
            self.d["progress"].pop(path, None); self.d["watched"][path] = 1
        else:
            self.d["progress"][path] = [int(pos), int(length)]
        self.save()

    def mark(self, path, watched):
        self.d["progress"].pop(path, None)
        if watched: self.d["watched"][path] = 1
        else: self.d["watched"].pop(path, None)
        self.save()


def fmt_dur(ms):
    m = int(ms // 60000)
    return f"{m // 60}h {m % 60:02d}m" if m >= 60 else (f"{m}m" if m else "<1m")


def thumb_path(path):
    return os.path.join(THUMBS, hashlib.md5(path.encode()).hexdigest() + ".jpg")


def load_meta():
    try:
        with open(META) as f: return json.load(f)
    except Exception:
        return {}


# ---------------------------------------------------------------- background work
class Scanner(QThread):
    found = pyqtSignal(list)

    def __init__(self, folders):
        super().__init__(); self.folders = list(folders)

    def run(self):
        out = []
        for root in self.folders:
            for dp, dn, fn in os.walk(root):
                dn[:] = [d for d in dn if not d.startswith(".")]
                for n in fn:
                    if os.path.splitext(n)[1].lower() in EXT:
                        try:
                            out.append(classify(root, os.path.join(dp, n)))
                        except Exception:
                            pass
        self.found.emit(out)


class Thumbs(QThread):
    """Makes a thumbnail (and records duration) for requested files, newest request first."""
    thumb = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.q, self.lock, self.ev, self.meta = collections.deque(), threading.Lock(), threading.Event(), load_meta()
        self.seen = set(); self.stop = False

    def request(self, paths):
        with self.lock:
            for p in reversed(paths):
                if p not in self.seen and not os.path.exists(thumb_path(p)):
                    self.seen.add(p); self.q.appendleft(p)
        self.ev.set()

    def run(self):
        os.makedirs(THUMBS, exist_ok=True)
        n = 0
        while not self.stop:
            self.ev.wait()
            with self.lock:
                p = self.q.popleft() if self.q else None
                drained = not self.q
                if drained: self.ev.clear()
            if p is None or self.stop:
                continue
            try:
                d = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=height", "-of", "json", p],
                                   capture_output=True, text=True, timeout=20).stdout
                j = json.loads(d or "{}")
                dur = float(j.get("format", {}).get("duration", 0) or 0)
                h = max([s.get("height", 0) or 0 for s in j.get("streams", [])] or [0])
                self.meta[p] = {"dur": int(dur * 1000), "h": h}
                t = max(5.0, dur * 0.12) if dur else 30.0
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.1f}", "-i", p, "-frames:v", "1",
                                "-vf", f"scale={CARD_W * 2}:-2", "-q:v", "4", thumb_path(p)], timeout=60,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                pass
            if os.path.exists(thumb_path(p)):
                self.thumb.emit(p)
            n += 1
            if n % 10 == 0 or drained:  # durations must not be lost at exit
                self.save_meta()
        self.save_meta()

    def shutdown(self):
        self.stop = True; self.ev.set(); self.wait(3000); self.save_meta()

    def save_meta(self):
        try:
            os.makedirs(CACHE, exist_ok=True)
            with open(META, "w") as f: json.dump(self.meta, f)
        except Exception:
            pass


# ---------------------------------------------------------------- cards
def card_icon(path, prog, watched=False):
    out = QPixmap(CARD_W, CARD_H); out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    clip = QPainterPath(); clip.addRoundedRect(QRectF(0, 0, CARD_W, CARD_H), 10, 10); p.setClipPath(clip)
    p.fillRect(0, 0, CARD_W, CARD_H, QColor(28, 28, 30))
    t = thumb_path(path) if path else ""
    if t and os.path.exists(t):
        img = QPixmap(t).scaled(CARD_W, CARD_H, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
        p.drawPixmap((CARD_W - img.width()) // 2, (CARD_H - img.height()) // 2, img)
    if watched:
        p.setBrush(QColor(0, 0, 0, 150)); p.setPen(Qt.PenStyle.NoPen); p.drawEllipse(CARD_W - 30, 8, 22, 22)
        p.setPen(QColor(255, 255, 255)); p.drawText(QRectF(CARD_W - 30, 8, 22, 22), Qt.AlignmentFlag.AlignCenter, "✓")
    if prog:
        p.fillRect(0, CARD_H - 5, CARD_W, 5, QColor(0, 0, 0, 170))
        p.fillRect(0, CARD_H - 5, int(CARD_W * prog[0] / max(1, prog[1])), 5, QColor(255, 255, 255))
    p.end()
    return QIcon(out)


class Grid(QListWidget):
    """A wrapped grid that sizes itself to its content so the page scrolls as a whole."""
    def __init__(self):
        super().__init__()
        self.setViewMode(QListView.ViewMode.IconMode); self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setMovement(QListView.Movement.Static); self.setWordWrap(True); self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setIconSize(QSize(CARD_W, CARD_H)); self.setGridSize(QSize(CARD_W + 24, CARD_H + 66))
        self.setSpacing(4); self.setUniformItemSizes(True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)

    def fit(self):
        gw, gh = self.gridSize().width() + 2 * self.spacing(), self.gridSize().height() + 2 * self.spacing()
        cols = max(1, (self.viewport().width() - 4) // max(1, gw))
        self.setFixedHeight(math.ceil(max(1, self.count()) / cols) * gh + 8)

    def resizeEvent(self, e):
        super().resizeEvent(e); self.fit()

    def wheelEvent(self, e):
        e.ignore()


class Library(QWidget):
    play = pyqtSignal(str)

    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store, self.items, self.view, self.nav = store, [], ("home",), []
        self.meta = load_meta(); self.cards = {}
        self.series, self.movies, self.entries, self.by_path = {}, [], {}, {}
        self.scanner = None
        self.thumbs = Thumbs(); self.thumbs.thumb.connect(self.on_thumb); self.thumbs.start()
        QApplication.instance().aboutToQuit.connect(self.thumbs.shutdown)
        self.setWindowTitle("Aurora · Library")
        self.setStyleSheet("""
            QWidget{background:#0b0b0c;color:#f2f2f7;font-size:13px;}
            QLineEdit{background:#1c1c1e;border:1px solid #2c2c2e;border-radius:8px;padding:7px 12px;min-width:220px;}
            QPushButton{background:#1c1c1e;border:1px solid #2c2c2e;border-radius:8px;padding:7px 14px;}
            QPushButton:hover{background:#2c2c2e;}
            QPushButton#nav{background:transparent;border:none;text-align:left;padding:10px 16px;font-size:14px;color:#98989f;border-radius:8px;}
            QPushButton#nav:hover{background:#1c1c1e;color:#fff;} QPushButton#nav:checked{background:#2c2c2e;color:#fff;font-weight:600;}
            QPushButton#primary{background:#f2f2f7;color:#0b0b0c;font-weight:600;border:none;}
            QListWidget{border:none;outline:none;background:transparent;}
            QListWidget::item{border-radius:10px;padding:6px;color:#d1d1d6;}
            QListWidget::item:hover{background:#1c1c1e;} QListWidget::item:selected{background:#2c2c2e;color:#fff;}
            QScrollArea{border:none;} QScrollBar:vertical{background:transparent;width:10px;margin:0;}
            QScrollBar::handle:vertical{background:#3a3a3c;border-radius:5px;min-height:40px;}
            QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}
            QLabel#sec{font-size:17px;font-weight:700;padding:14px 4px 2px 4px;} QLabel#h1{font-size:26px;font-weight:700;}
            QMenu{background:#2c2c2e;border:1px solid #3a3a3c;padding:6px;} QMenu::item{padding:6px 18px;} QMenu::item:selected{background:#48484a;}
        """)
        side = QVBoxLayout(); side.setSpacing(2)
        logo = QLabel("Aurora"); logo.setStyleSheet("font-size:20px;font-weight:700;padding:6px 16px 14px 16px;"); side.addWidget(logo)
        self.navb = {}
        for key, label in (("home", "Home"), ("movies", "Movies"), ("tv", "TV Shows"), ("collections", "Collections"),
                           ("other", "Clips & other")):
            b = QPushButton(label.replace("&", "&&")); b.setObjectName("nav"); b.setCheckable(True)
            b.clicked.connect(lambda _=False, k=key: self.go((k,), reset=True)); side.addWidget(b); self.navb[key] = b
        side.addStretch(1)
        self.status = QLabel(""); self.status.setStyleSheet("color:#98989f;padding:0 16px;"); self.status.setWordWrap(True)
        self.b_fold = QPushButton("Folders"); self.b_fold.clicked.connect(self.folder_menu)
        side.addWidget(self.status); side.addWidget(self.b_fold)
        sidew = QWidget(); sidew.setLayout(side); sidew.setFixedWidth(210)

        self.b_back = QPushButton("‹ Back"); self.b_back.clicked.connect(self.back)
        self.title = QLabel(""); self.title.setObjectName("h1")
        self.b_act = QPushButton(""); self.b_act.setObjectName("primary"); self.b_act.clicked.connect(self._act)
        self.search = QLineEdit(); self.search.setPlaceholderText("Search titles"); self.search.textChanged.connect(self.on_search)
        head = QHBoxLayout(); head.addWidget(self.b_back); head.addWidget(self.title); head.addSpacing(12); head.addWidget(self.b_act)
        head.addStretch(1); head.addWidget(self.search)
        self.body = QWidget(); self.bl = QVBoxLayout(self.body); self.bl.setContentsMargins(0, 0, 8, 24); self.bl.setSpacing(2)
        self.scroll = QScrollArea(); self.scroll.setWidgetResizable(True); self.scroll.setWidget(self.body)
        right = QVBoxLayout(); right.addLayout(head); right.addWidget(self.scroll, 1)
        lay = QHBoxLayout(self); lay.setContentsMargins(16, 20, 24, 14); lay.addWidget(sidew); lay.addLayout(right, 1)
        self._act_fn = None
        self.rescan()
        self.auto = QTimer(self, interval=60000); self.auto.timeout.connect(self._auto_rescan); self.auto.start()

    # ------------------------------------------------ data
    def _auto_rescan(self):
        if self.isVisible(): self.rescan()  # new files and folders show up without a manual rescan

    def showEvent(self, e):
        super().showEvent(e)
        if self.items: self.rescan()

    def rescan(self):
        if self.scanner and self.scanner.isRunning(): return
        if not self.store.folders:
            self.status.setText("No folders yet. Use Folders to add one."); self.items = []; self.build_index(); self.render(); return
        self.status.setText("Scanning…")
        self.scanner = Scanner(self.store.folders)
        self.scanner.found.connect(self.on_found); self.scanner.start()

    def on_found(self, items):
        sig = lambda l: sorted((i["path"], i["mtime"]) for i in l)
        first = not self.items and not self.by_path
        if not first and sig(items) == sig(self.items):  # nothing new on disk: keep the page and scroll position
            self.status.setText(f"{len(self.entries)} titles · {len(self.items)} files"); return
        self.items = items
        for it in self.items:
            ov = self.store.d["overrides"].get(it["path"])
            if ov: it.update(ov)
        self.build_index(); self.render()
        self.status.setText(f"{len(self.entries)} titles · {len(self.items)} files")

    def build_index(self):
        """Group files by their first folder under the library root: loose files are their own card, a folder is one card."""
        self.by_path = {i["path"]: i for i in self.items}
        groups = collections.OrderedDict()
        for i in self.items:
            groups.setdefault((i["root"], i["rel"][0]), []).append(i)
        self.entries = {}
        for key, items in groups.items():
            folder = len(items[0]["rel"]) > 1
            main = sorted([x for x in items if x["kind"] != "extra"] or items, key=self.sort_key)
            c = collections.Counter(x["kind"] for x in items)
            if not folder:
                typ = "show" if items[0]["kind"] == "episode" else items[0]["kind"]
            elif c["episode"] and c["episode"] >= c["movie"]: typ = "show"
            elif c["movie"] >= 2: typ = "collection"
            elif c["movie"] == 1: typ = "movie"
            elif c["clip"]: typ = "clip"
            else: typ = "extra"
            if folder:
                name = os.path.basename(os.path.join(key[0], key[1]))
                title = folder_title(name)[0] or name
                if title.islower(): title = title.title()
                if typ == "show" and re.match(r"^(untitled|new|unnamed)\b", name, re.I):  # a placeholder folder name: use the show's own name
                    names = collections.Counter(x["series"] for x in items if x["kind"] == "episode" and x["series"])
                    if names: title = names.most_common(1)[0][0]
            else:
                title = items[0]["title"]
            eps = sorted([x for x in items if x["kind"] == "episode"], key=self.sort_key)
            seasons = {x["season"] for x in eps if x["season"]}
            if typ == "show": sub = f"{len(eps)} episodes" + (f" · {len(seasons)} seasons" if len(seasons) > 1 else "")
            elif typ == "collection": sub = f"{c['movie']} titles"
            elif typ == "extra": sub = f"{len(items)} bonus videos"
            elif typ == "movie": sub = str(main[0]["year"] or "") if folder else (str(items[0]["year"]) if items[0]["year"] else "")
            else: sub = ""
            self.entries[key] = {"key": key, "folder": folder, "title": title, "type": typ, "sub": sub, "items": sorted(items, key=self.sort_key),
                                 "eps": eps, "thumb": main[0]["path"], "mtime": max(x["mtime"] for x in items)}
        # kept for search / progress lookups
        self.series = {k: e for k, e in self.entries.items() if e["type"] == "show"}
        self.movies = [e for e in self.entries.values() if e["type"] == "movie"]

    @staticmethod
    def sort_key(i):
        return (i["season"] or 0, i["episode"] if i["episode"] is not None else 0, i["order"] if i["order"] is not None else 9999,
                i["year"] or 0, i["title"].lower())

    # ------------------------------------------------ navigation
    def go(self, view, reset=False):
        if reset: self.nav = []
        elif self.view != view: self.nav.append(self.view)
        self.view = view
        self.search.blockSignals(True); self.search.clear(); self.search.blockSignals(False)
        self.render()

    def back(self):
        if self.nav:
            self.view = self.nav.pop(); self.render()

    def refresh_progress(self):
        self.render()

    def on_search(self, text):
        if text.strip():
            if self.view[0] != "search":
                self.nav.append(self.view); self.view = ("search",)
            self.render()
        elif self.view[0] == "search":
            self.back()

    # ------------------------------------------------ card building
    def ep_label(self, e):
        return f"S{e['season']:02d}·E{e['episode']:02d}" if e["season"] else f"E{e['episode']}"

    def item_card(self, it, show_series=False):
        p = it["path"]; prog = self.store.progress(p); w = self.store.watched(p)
        m = self.thumbs.meta.get(p) or self.meta.get(p) or {}
        dur = fmt_dur(m["dur"]) if m.get("dur") else ""
        if it["kind"] == "episode":
            title = (it["series"] + " · " if show_series and it["series"] else "") + it["title"]
            sub = " · ".join(x for x in (self.ep_label(it), dur) if x)
        elif it["kind"] == "extra":
            title = it["title"]; sub = " · ".join(x for x in (it.get("parent"), dur) if x)
        else:
            title = it["title"]; sub = " · ".join(x for x in (str(it["year"]) if it["year"] else "", dur) if x)
        return {"act": ("play", p), "title": title, "sub": sub, "thumb": p, "prog": prog, "watched": w}

    def entry_card(self, e):
        label = {"show": "Show", "collection": "Collection", "extra": "Bonus", "clip": "", "movie": "Movie"}.get(e["type"], "")
        sub = e["sub"] if e["type"] in ("show", "collection", "extra") else " · ".join(x for x in (label if e["folder"] else "", e["sub"]) if x)
        if not e["folder"] or (len(e["items"]) == 1):
            it = e["items"][0]; c = self.item_card(it)
            c["title"] = e["title"] if e["folder"] else c["title"]
            return c
        return {"act": ("entry", e["key"]), "title": e["title"], "sub": sub, "thumb": e["thumb"], "prog": None, "watched": False}

    def next_episode(self, e):
        eps = e["eps"]
        paths = {x["path"]: n for n, x in enumerate(eps)}
        last = next((p for p in self.store.d["recent"] if p in paths), None)
        if last is None: return eps[0], False, False
        n = paths[last]
        if self.store.progress(last): return eps[n], True, True
        return (eps[n + 1], False, True) if n + 1 < len(eps) else (eps[n], False, True)

    def sub_label(self, it):
        dirs = it["rel"][1:-1]
        return " / ".join(re.sub(r"[._]+", " ", d).strip() for d in dirs)

    # ------------------------------------------------ rendering
    def section(self, title, cards):
        if not cards: return
        if title:
            l = QLabel(title); l.setObjectName("sec"); self.bl.addWidget(l)
        g = Grid()
        for c in cards:
            it = QListWidgetItem(card_icon(c["thumb"], c["prog"], c["watched"]), c["title"] + (f"\n{c['sub']}" if c["sub"] else ""))
            it.setData(Qt.ItemDataRole.UserRole, c["act"]); it.setSizeHint(QSize(CARD_W + 24, CARD_H + 66))
            g.addItem(it); self.cards.setdefault(c["thumb"], []).append((it, c))
        g.itemClicked.connect(self.activate); g.itemActivated.connect(self.activate)
        g.customContextMenuRequested.connect(lambda pos, gg=g: self.item_menu(gg, pos))
        g.fit(); self.bl.addWidget(g)
        self.thumbs.request([c["thumb"] for c in cards if c["thumb"]])

    def natural(self, s):
        return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]

    def render(self):
        self.cards = {}
        while self.bl.count():
            w = self.bl.takeAt(0).widget()
            if w: w.setParent(None); w.deleteLater()
        v = self.view; k = v[0]
        for key, b in self.navb.items(): b.setChecked(key == k)
        self.b_back.setVisible(bool(self.nav)); self._act_fn = None; self.b_act.hide()
        T = {"home": "Home", "movies": "Movies", "tv": "TV Shows", "collections": "Collections", "other": "Clips & other", "search": "Search"}
        self.title.setText(T.get(k, ""))
        ents = sorted(self.entries.values(), key=lambda e: e["title"].lower())
        if k == "home":
            cont = [self.by_path[p] for p in self.store.d["recent"] if p in self.by_path and self.store.progress(p)]
            self.section("Continue watching", [self.item_card(i, True) for i in cont[:12]])
            nxt = []
            for e in self.entries.values():
                if e["type"] == "show" and e["eps"]:
                    ep, inprog, started = self.next_episode(e)
                    if started and not inprog: nxt.append(ep)
            self.section("Up next", [self.item_card(x, True) for x in nxt[:8]])
            self.section("Library", [self.entry_card(e) for e in ents])
            if not self.items: self.empty()
        elif k in ("movies", "tv", "collections", "other"):
            want = {"movies": ("movie",), "tv": ("show",), "collections": ("collection",), "other": ("clip", "extra")}[k]
            self.section("", [self.entry_card(e) for e in ents if e["type"] in want])
        elif k == "entry" and tuple(v[1]) in self.entries:
            e = self.entries[tuple(v[1])]; self.title.setText(e["title"])
            if e["type"] == "show" and e["eps"]:
                ep, inprog, started = self.next_episode(e)
                self.b_act.setText(("▶ Continue " if started else "▶ Play ") + self.ep_label(ep))
                self._act_fn = lambda p=ep["path"]: self.play.emit(p); self.b_act.show()
            secs = collections.OrderedDict()
            for it in e["items"]:
                secs.setdefault(self.sub_label(it), []).append(it)
            def prio(label):
                if not label: return (-1, [])
                kinds = {x["kind"] for x in secs[label]}
                if re.match(r"^(season|series|s)\s*\d", label, re.I): return (0, self.natural(label))
                return (2 if kinds == {"extra"} else 1, self.natural(label))
            for label in sorted(secs, key=prio):
                self.section(label or ("Videos" if len(secs) > 1 else ""), [self.item_card(x) for x in secs[label]])
        elif k == "search":
            q = self.search.text().lower().strip()
            hit = lambda i: q in i["title"].lower() or q in (i.get("series") or "").lower() or q in os.path.basename(i["path"]).lower()
            self.section("Titles", [self.entry_card(e) for e in ents if q in e["title"].lower()][:60])
            self.section("Videos", [self.item_card(i, True) for i in self.items if hit(i)][:60])
        self.bl.addStretch(1)

    def empty(self):
        l = QLabel("Nothing here yet. Add a folder with Folders (bottom left)."); l.setStyleSheet("color:#98989f;padding:40px;"); self.bl.addWidget(l)

    def on_thumb(self, p):
        for it, c in self.cards.get(p, []):
            it.setIcon(card_icon(c["thumb"], c["prog"], c["watched"]))

    # ------------------------------------------------ actions
    def _act(self):
        if self._act_fn: self._act_fn()

    def activate(self, it):
        kind, val = it.data(Qt.ItemDataRole.UserRole)
        if kind == "play": self.play.emit(val)
        else: self.go((kind, tuple(val)))

    def item_menu(self, grid, pos):
        it = grid.itemAt(pos)
        if not it: return
        kind, path = it.data(Qt.ItemDataRole.UserRole)
        if kind != "play": return
        prog = self.store.progress(path)
        m = QMenu(self)
        if prog: m.addAction("Resume").triggered.connect(lambda: self.play.emit(path))
        m.addAction("Play from the beginning").triggered.connect(lambda: (self.store.d["progress"].pop(path, None), self.store.save(), self.play.emit(path)))
        m.addSeparator()
        if self.store.watched(path) or prog:
            m.addAction("Mark as unwatched").triggered.connect(lambda: (self.store.mark(path, False), self.render()))
        if not self.store.watched(path):
            m.addAction("Mark as watched").triggered.connect(lambda: (self.store.mark(path, True), self.render()))
        m.addSeparator()
        m.addAction("Rename / reclassify…").triggered.connect(lambda: self.reclassify(path))
        m.addAction("Show in folder").triggered.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path))))
        m.exec(grid.mapToGlobal(pos))

    def reclassify(self, path):
        it = self.by_path.get(path)
        if not it: return
        title, ok = QInputDialog.getText(self, "Title", "Title:", text=it["title"])
        if not ok: return
        kind, ok = QInputDialog.getItem(self, "Category", "Category:", KINDS, KINDS.index(it["kind"]), False)
        if not ok: return
        ov = {"title": title.strip() or it["title"], "kind": kind}
        if kind == "episode":
            ser, ok = QInputDialog.getText(self, "Series", "Series name:", text=it.get("series") or "")
            if not ok: return
            sn, ok = QInputDialog.getInt(self, "Season", "Season (0 = none):", it.get("season") or 0, 0, 99)
            if not ok: return
            ep, ok = QInputDialog.getInt(self, "Episode", "Episode number:", it.get("episode") or 1, 0, 9999)
            if not ok: return
            ov.update(series=ser.strip() or "Unknown", season=sn or None, episode=ep, ep_title=ov["title"])
        self.store.d["overrides"][path] = ov; self.store.save()
        it.update(ov); self.build_index(); self.render()

    def folder_menu(self):
        m = QMenu(self)
        m.addAction("Add folder…").triggered.connect(self.add_folder)
        if self.store.folders:
            m.addSeparator()
            for f in self.store.folders:
                m.addAction("Remove  " + f).triggered.connect(lambda _=False, ff=f: self.remove_folder(ff))
        m.addSeparator()
        m.addAction("Rescan").triggered.connect(self.rescan)
        m.exec(self.b_fold.mapToGlobal(self.b_fold.rect().topLeft()))

    def add_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Add a folder to the library", os.path.expanduser("~"))
        if d and d not in self.store.folders:
            self.store.folders.append(d); self.store.save(); self.rescan()

    def remove_folder(self, f):
        self.store.folders.remove(f); self.store.save(); self.rescan()
