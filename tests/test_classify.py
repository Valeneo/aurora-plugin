# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Dhairya Katala. Aurora Plugin is free software under the GNU GPL v3; see LICENSE.
"""Regression tests for naming/classification. Run: .venv/bin/python tests/test_classify.py"""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from classify import classify

CASES = [
    # (relative path, size MB, expected fields)
    ("[SubGroup] Starfall Saga Complete (001-500 + Movies) [1080p]/Season 01/[SubGroup] Starfall Saga - 001 - Homecoming.mkv", 100,
     dict(kind="episode", series="Starfall Saga", season=1, episode=1, title="Homecoming")),
    ("[SubGroup] Starfall Saga Complete (001-500 + Movies) [1080p]/Season 22/[SubGroup] Starfall Saga - 480 - Something Else.mkv", 100,
     dict(kind="episode", series="Starfall Saga", season=22, episode=480)),
    ("[SubGroup] Starfall Saga Complete (001-500 + Movies) [1080p]/Movies/[SubGroup] Starfall Saga The Movie 02 - Bonds (2008).mkv", 1500,
     dict(kind="movie", year=2008)),
    ("[SubGroup] Starfall Saga Complete (001-500 + Movies) [1080p]/NC/NCED/01 - Shooting Star.mkv", 80,
     dict(kind="extra", parent="Starfall Saga")),
    ("untitled folder/Iron.Lotus.S03E12.Harbor.Gate.1080p.WEB-DL.DDP2.0.H.264-GRP.mkv", 900,
     dict(kind="episode", series="Iron Lotus", season=3, episode=12, title="Harbor Gate")),
    ("untitled folder/example.pm_Iron_Lotus_-_58_1080p_SubGroup.mp4", 900,
     dict(kind="episode", series="Iron Lotus", episode=58)),
    ("The Quiet Harbor (2026) 2160p WEB-DL DV HDR 10bit HEVC [French DDP 5.1  English DDP 5.1] x265 (GRP-UHD).mkv", 9000,
     dict(kind="movie", title="The Quiet Harbor", year=2026)),
    ("The.Long.Voyage.2026.2160p.Hybrid.UHD.BluRay.REMUX.DV.HDR10+.MULTi.DTS.MA.H265-GRP/The.Long.Voyage.2026.2160p.Hybrid.UHD.BluRay.REMUX.DV.HDR10+.MULTi.DTS.MA.H265-GRP.mkv", 9000,
     dict(kind="movie", title="The Long Voyage", year=2026)),
    ("Paper Kites (2015).mkv", 2000, dict(kind="movie", title="Paper Kites", year=2015)),
    ("heroes/15. Comet Rangers Vol 2.mkv", 3000, dict(kind="movie", title="Comet Rangers Vol 2", collection="Heroes", order=15)),
    ("heroes/39. Silver Panther Kingdom Rising.mkv", 3000, dict(kind="movie", title="Silver Panther Kingdom Rising", collection="Heroes", order=39)),
    ("Night Signal (2025) (1080p BluRay x265 10bit TrueHD Atmos 7.1 GRP)/Featurettes/Gag Reel.mkv", 200,
     dict(kind="extra", title="Gag Reel", parent="Night Signal")),
    ("untitled.mp4", 40, dict(kind="clip")),
    ("ufntitled.mp4", 40, dict(kind="clip")),
    ("Screencast_2026-12-01.mp4", 80, dict(kind="clip")),
    ("Show Name/Season 02/Show.Name.S02E05.720p.mkv", 300, dict(kind="episode", series="Show Name", season=2, episode=5)),
]


def main():
    root = tempfile.mkdtemp()
    bad = 0
    for rel, mb, want in CASES:
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "wb").close()  # empty file; the size is faked below (a real multi-GB file fills a Windows disk)
        real_stat = os.stat
        fake = os.stat_result((0o100644, 0, 0, 1, 0, 0, mb * 1024 * 1024, 0, 0, 0))
        os.stat = lambda p, *a, **k: fake if p == path else real_stat(p, *a, **k)
        try:
            got = classify(root, path)
        finally:
            os.stat = real_stat
        miss = {k: (v, got.get(k)) for k, v in want.items() if got.get(k) != v}
        if miss:
            bad += 1
            print("FAIL", rel[-70:], {k: f"want {a!r} got {b!r}" for k, (a, b) in miss.items()})
    print(f"{len(CASES) - bad}/{len(CASES)} classification cases pass")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
