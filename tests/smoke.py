# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Dhairya Katala. Aurora Plugin is free software under the GNU GPL v3; see LICENSE.
"""Smoke test: libVLC really plays a file on this machine, and the Qt modules import.
Needs VLC and ffmpeg installed. Run: python tests/smoke.py"""
import os, subprocess, sys, tempfile, time

def make_clip(path):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=25:duration=3",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=3", "-shortest", "-pix_fmt", "yuv420p", path], check=True)

def play_check(path):
    import vlc
    inst = vlc.Instance("--quiet", "--no-video", "--aout=dummy")
    mp = inst.media_player_new(); mp.set_media(inst.media_new(path)); mp.play()
    t0 = time.time(); ok = False
    while time.time() - t0 < 20:
        if mp.get_state() == vlc.State.Playing and mp.get_time() > 300: ok = True; break
        if mp.get_state() in (vlc.State.Error, vlc.State.Ended): break
        time.sleep(0.1)
    length = mp.get_length(); mp.stop()
    assert ok, "libVLC never reached playing state"
    assert length > 1500, f"unexpected length {length} ms"
    print(f"libVLC {vlc.libvlc_get_version().decode()} played the clip ({length} ms)")

def qt_check():
    if sys.platform.startswith("linux"):
        print("Qt import check skipped on Linux (aurora.py forces the xcb platform)"); return
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt6.QtWidgets import QApplication
    app = QApplication([])
    import classify, library, settings, aurora  # noqa: F401
    print("PyQt6 + Aurora modules import and load")

if __name__ == "__main__":
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    with tempfile.TemporaryDirectory() as d:
        clip = os.path.join(d, "clip.mp4"); make_clip(clip); play_check(clip)
    qt_check(); print("smoke test passed")
