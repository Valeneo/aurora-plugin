# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Dhairya Katala. Aurora Plugin is free software under the GNU GPL v3; see LICENSE.
"""Turn messy file paths into clean titles and a kind: movie / episode / extra / clip.

Handles release-style names (guessit), numbered collection folders ("39. Title.mkv"),
bonus-feature folders (Featurettes, Extras, NC...), series with Season folders,
and personal recordings ("untitled.mp4", screencasts).
"""
import os, re
from guessit import guessit

EXTRA_DIRS = re.compile(r"^(featurettes?|extras?|bonus|bonus features?|behind the scenes|deleted scenes|trailers?|"
                        r"interviews?|specials? features?|nc|ncop|nced|creditless|samples?)$", re.I)
EXTRA_NAME = re.compile(r"\b(gag reel|featurette|behind the scenes|deleted scene|bloopers?|making of|trailer|teaser)\b", re.I)
CLIP_NAME = re.compile(r"^(untitled|ufntitled|untitv\w*|screencast|screen ?recording|recording|vid[_-]?\d+|img[_-]?\d+|"
                       r"video[_ -]?\d*|new project|test|clip)\b", re.I)
SITE_PREFIX = re.compile(r"^[\w-]*\.(pm|com|net|org|to|me|cc|tv)[ _.\-]+", re.I)
GROUP_PREFIX = re.compile(r"^\s*\[[^\]]*\]\s*")
NUM_PREFIX = re.compile(r"^\s*(\d{1,3})[.)]\s+(.*)$")
SEASON_DIR = re.compile(r"^(season|series|s)\s*[-_ ]?(\d{1,2})$", re.I)
NOISE = re.compile(r"\b(complete|dual audio|multi|1080p|2160p|720p|480p|4k|uhd|hevc|x26[45]|bluray|blu-ray|web-?dl|webrip|remux|"
                   r"10bit|hdr10?\+?|dv|aac|ddp?\d?\.?\d?|atmos|truehd|eng sub|\d{3}-\d{3}|\+ movies)\b", re.I)


def _strip_noise(s):
    s = SITE_PREFIX.sub("", s)
    s = GROUP_PREFIX.sub("", s)
    return s


def _tidy(t):
    t = re.sub(r"[._]+", " ", t or "")
    t = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", t)
    t = NOISE.sub(" ", t)
    return re.sub(r"\s+", " ", t).strip(" -+([")


def folder_title(name):
    """Best title for a folder like 'Night Signal (2025) (1080p BluRay ...)' or '[Group] Show Complete (001-500)'."""
    g = guessit(_strip_noise(name) + ".mkv")
    t = g.get("title") or _tidy(name)
    return _tidy(t), g.get("year")


def classify(root, path):
    rel = os.path.relpath(path, root)
    parts = rel.split(os.sep)
    fname = os.path.splitext(parts[-1])[0]
    dirs = parts[:-1]
    it = {"path": path, "kind": "movie", "title": "", "year": None, "series": None, "season": None, "episode": None,
          "ep_title": None, "collection": None, "order": None, "parent": None, "group": None, "root": root, "rel": parts}
    try:
        st = os.stat(path); it["mtime"], it["size"] = st.st_mtime, st.st_size
    except OSError:
        it["mtime"], it["size"] = 0, 0

    # 1. bonus features: any ancestor folder named like Featurettes/Extras/NC, or an obvious filename
    extra_at = next((i for i, d in enumerate(dirs) if EXTRA_DIRS.match(d)), None)
    if extra_at is not None or EXTRA_NAME.search(fname):
        owner = dirs[extra_at - 1] if (extra_at or 0) > 0 else (dirs[-1] if dirs else "")
        it["kind"] = "extra"
        it["title"] = _tidy(_strip_noise(fname)) or fname
        it["parent"] = folder_title(owner)[0] if owner else None
        sub = dirs[(extra_at or 0):]
        it["group"] = " / ".join(_tidy(d) for d in sub) if extra_at is not None else "Bonus"
        return it

    clean = _strip_noise(fname)

    # 2. numbered collection files: "39. Black Panther Wakanda Forever.mkv" inside a folder
    m = NUM_PREFIX.match(clean)
    if m and dirs:
        it["order"] = int(m.group(1))
        g = guessit(m.group(2) + ".mkv")
        it["title"] = _tidy(re.sub(r"\(?\b(19|20)\d\d\b\)?", " ", m.group(2))) or _tidy(g.get("title")); it["year"] = g.get("year")
        it["collection"] = _tidy(dirs[-1]).title()
        return it

    # 3. episodes (Season folders, SxxExx, "Show - 058 - Title")
    season_dir = next((int(SEASON_DIR.match(d).group(2)) for d in reversed(dirs) if SEASON_DIR.match(d)), None)
    hint = (f"Season {season_dir:02d}/" if season_dir else "") + clean + os.path.splitext(parts[-1])[1]
    g = guessit(hint)
    in_movies_dir = any(d.lower() in ("movies", "movie", "films") for d in dirs)
    is_ep = g.get("type") == "episode" and not in_movies_dir and not re.search(r"\bthe movie\b", clean, re.I)
    if is_ep and (g.get("episode") is not None):
        ep = g.get("episode")
        if isinstance(ep, list): ep = ep[0]
        anime = re.search(r"\s-\s(\d{1,4})(?:v\d+)?(?:\s-\s|$)", clean)  # "Show - 480 - Title": guessit misreads 480/720/1080 as sizes
        if anime: ep = int(anime.group(1))
        series = _tidy(g.get("title"))
        # a folder name is often a cleaner series name than a noisy release title
        it.update(kind="episode", series=series or folder_title(dirs[-1])[0] if dirs else series,
                  season=season_dir or (g.get("season") if isinstance(g.get("season"), int) and g.get("season") < 100 else None),
                  episode=ep, ep_title=_tidy(g.get("episode_title")) or None)
        it["title"] = it["ep_title"] or f"Episode {ep}"
        return it

    # 4. movies vs personal clips
    g = guessit(clean + ".mkv")
    title = _tidy(g.get("title") or clean)
    year = g.get("year")
    if year is None and (CLIP_NAME.match(fname) or (it["size"] and it["size"] < 400 * 1024 * 1024 and not re.search(r"[A-Za-z]{4,}\s+[A-Za-z]{3,}", title))):
        it["kind"] = "clip"
    if not title or title.lower() == "untitled":
        title = _tidy(fname) or fname
    # anime-style "Movie 02 - Bonds (2008)" inside a Movies folder keeps its full name
    if in_movies_dir:
        title = _tidy(g.get("title") or clean)
        if g.get("episode_title"): title = f"{title} {g.get('episode')}: {_tidy(g.get('episode_title'))}" if g.get("episode") else f"{title}: {_tidy(g.get('episode_title'))}"
        it["collection"] = folder_title(dirs[0])[0] + " movies" if len(dirs) > 1 else None
        year = year or (g.get("season") if isinstance(g.get("season"), int) and 1950 < g.get("season") < 2100 else None)
    # movie wrapped in its own folder: the file name can be bare junk, trust the folder if the file has no year
    if it["kind"] == "movie" and year is None and dirs and not in_movies_dir:
        ft, fy = folder_title(dirs[-1])
        if fy:
            title, year = ft, fy
    it["title"], it["year"] = title, year
    return it


def group_key(s):
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())
