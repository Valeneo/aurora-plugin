<h1 align="center">Aurora Plugin</h1>

<p align="center">
  A dark, quiet video player with a Netflix-style library, running on the VLC engine.<br>
  Point it at your folders and stop opening them by hand.
</p>

<p align="center">
  <a href="https://github.com/Valeneo/aurora-plugin/actions/workflows/tests.yml"><img alt="tests" src="https://github.com/Valeneo/aurora-plugin/actions/workflows/tests.yml/badge.svg"></a>
  <img alt="license" src="https://img.shields.io/badge/license-GPL--3.0-blue">
  <img alt="python" src="https://img.shields.io/badge/python-3.10%2B-informational">
  <img alt="engine" src="https://img.shields.io/badge/engine-libVLC%203-orange">
</p>

<p align="center"><img src="docs/screenshots/library.png" alt="Aurora library home" width="860"></p>

Aurora is a front end, not a VLC skin or plugin. VLC (libVLC) does the decoding and playback, so
anything VLC plays, Aurora plays. Aurora replaces the window around it: a minimal player in the
style of Apple TV and mpv/uosc, plus a library that understands messy folders.

## Features

**Library that sorts itself**
- One card per title: a loose file is its own card, and a folder (with all its subfolders) is
  one show, movie or collection.
- Release names are cleaned up (`The.Long.Voyage.2026.2160p.UHD.BluRay.REMUX-GRP` becomes *The Long Voyage · 2026*).
- Detects TV shows (`S01E05`, `Season 02/` folders, anime-style `Show - 480 - Title`), numbered
  collections (`15. Title.mkv`), bonus folders (Featurettes, Extras, NC/NCOP/NCED) and personal
  recordings (`untitled.mp4`, screencasts).
- Home, Movies, TV Shows, Collections, Clips & other, plus search across titles and files.
- Thumbnails and durations are made in the background with ffmpeg.
- New files show up on their own (rescans every minute and when the library opens).
- Wrong guess? Right-click → *Rename / reclassify*. Your fix sticks across rescans.

<p align="center"><img src="docs/screenshots/show.png" alt="A show, split into seasons" width="860"></p>

**Player**

<p align="center"><img src="docs/screenshots/player.png" alt="Player with the audio, subtitle and speed menu" width="860"></p>

- Video in the same window as the library. Esc takes you back.
- Control bar that fades out while watching; seek, ±10 s, volume, audio and subtitle tracks, speed.
- Resume: a banner at the top offers *Resume* or *Start over* (or set it to always / never resume).

<p align="center"><img src="docs/screenshots/resume.png" alt="Resume banner" width="860"></p>

- Continue watching, Up next for shows, watched marks.
- GPU decoding on by default (VA-API on Linux; VLC's own choice on Windows and macOS).

**Settings that VLC has**

<p align="center"><img src="docs/screenshots/settings.png" alt="Settings dialog" width="640"></p>

- Picture: brightness, contrast, saturation, gamma, hue, aspect ratio, deinterlacing.
- Audio: output device, stereo mode, equalizer presets, audio delay.
- Subtitles: external files, subtitle delay.
- Video output, hardware decoding, and a box for any raw VLC command-line option.

## Install

You need **VLC** (for libVLC), **ffmpeg** (for thumbnails) and **Python 3.10+**.

### Debian / Ubuntu (apt)

```sh
sudo install -d /etc/apt/keyrings
curl -fsSL https://repository.valeneo.space/valeneo.gpg | sudo tee /etc/apt/keyrings/valeneo.gpg >/dev/null
echo "deb [signed-by=/etc/apt/keyrings/valeneo.gpg] https://repository.valeneo.space stable main" | sudo tee /etc/apt/sources.list.d/valeneo.list
sudo apt update && sudo apt install aurora-plugin
```

### Build requirements

Everything Aurora needs besides Python packages is a system library or tool:

| Need | Debian / Ubuntu | Fedora | Arch |
| --- | --- | --- | --- |
| VLC (libVLC 3) | `vlc` | `vlc` (RPM Fusion) | `vlc` |
| ffmpeg + ffprobe | `ffmpeg` | `ffmpeg` | `ffmpeg` |
| Python 3.10+ with venv | `python3 python3-venv` | `python3` | `python` |
| Qt's xcb platform libs | `libxcb-cursor0` | `xcb-util-cursor` | `xcb-util-cursor` |

The Python packages (`requirements.txt`: python-vlc, PyQt6, guessit) are installed into a private
virtualenv by `./install.sh`, or by hand as shown below. No compiler is needed: all of them ship wheels.

### Linux, from source

```sh
git clone https://github.com/Valeneo/aurora-plugin.git
cd aurora-plugin
./install.sh
```

The script checks for VLC and ffmpeg, builds a private virtualenv, adds an `aurora` command, and
registers Aurora as the app that opens video files. `./install.sh --uninstall` reverses it.

> Use the system Python (`/usr/bin/python3`). Conda/Miniconda Pythons ship an older glib that stops
> VLC loading its codecs (black video, "failed to decode"). The installer picks the system one for you.

### Windows and macOS (experimental)

Embedding uses the native handle on each platform (`set_hwnd` / `set_nsobject`), but these builds are
not tested yet. Reports and fixes are welcome.

```sh
git clone https://github.com/Valeneo/aurora-plugin.git
cd aurora-plugin
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt      # macOS: .venv/bin/pip
.venv/Scripts/python aurora.py                     # macOS: .venv/bin/python aurora.py
```

Install VLC itself first (64-bit, same architecture as your Python) and make sure `ffmpeg` is on your PATH.

## Usage

```sh
aurora                 # opens the library
aurora movie.mkv       # plays a file directly
```

In the library, use **Folders → Add folder…** to add the folders you want indexed.

| Key | Action |
| --- | --- |
| Space | Play / pause |
| ← / → | Back / forward 10 s |
| ↑ / ↓, mouse wheel | Volume |
| F, double-click | Fullscreen |
| M | Mute |
| O | Open a file |
| , | Settings |
| Esc | Leave fullscreen, then back to the library |

## Where your data lives

| What | Where |
| --- | --- |
| Library folders, resume points, watched marks, renames | `~/.config/aurora/library.json` |
| Settings | `~/.config/aurora/settings.json` |
| Thumbnails and durations | `~/.cache/aurora/` |

Nothing leaves your machine. Aurora has no network features, no accounts and no telemetry.

## How it works

| File | Role |
| --- | --- |
| `aurora.py` | Player window: embeds libVLC, control bar, resume banner, keys |
| `library.py` | Library store, background scanner and thumbnailer, the browser UI |
| `classify.py` | Turns file paths into titles and kinds (movie, episode, extra, clip) using [guessit](https://github.com/guessit-io/guessit) plus folder rules |
| `settings.py` | Preferences and the settings dialog |
| `tests/test_classify.py` | Naming and classification regression cases |

## Development

```sh
.venv/bin/python tests/test_classify.py
```

Naming bugs are the most useful thing to report: open an issue with the file's path relative to
your library folder (rename the title if you prefer) and what Aurora showed. Then add it as a case in
`tests/test_classify.py`. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Known limits

- libVLC 3 embeds through X11, so on Wayland Aurora runs through XWayland.
- VLC 3 has no NVIDIA NVDEC decoder. On hybrid laptops the integrated GPU (VA-API) decodes, which
  handles 4K HEVC 10-bit comfortably.
- Windows and macOS are untested.

## License

[GPL-3.0](LICENSE) (`GPL-3.0-only`, which is what PyQt6's license requires). Every source file carries an SPDX header.
Dependencies, all installed separately and not bundled: PyQt6 (GPL-3.0), python-vlc (LGPL-2.1+), guessit (LGPL-3.0+),
libVLC (LGPL-2.1+), ffmpeg (LGPL/GPL, depending on your build). Aurora uses [libVLC](https://www.videolan.org/vlc/libvlc.html) through
[python-vlc](https://github.com/oaubert/python-vlc) and [PyQt6](https://www.riverbankcomputing.com/software/pyqt/).
It is not affiliated with VideoLAN.
