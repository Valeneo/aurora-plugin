#!/bin/sh
# Installs Aurora Plugin and makes it the app that opens video files (as "VLC media player").
# Usage: ./install.sh            install / update
#        ./install.sh --uninstall  remove launcher, desktop entry and mime defaults (keeps your library data)
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
BIN="$HOME/.local/bin"
APPS="$HOME/.local/share/applications"
CFG="$HOME/.config/aurora"
MIMES="video/mp4 video/x-matroska video/webm video/x-msvideo video/quicktime video/mpeg video/x-flv video/ogg video/x-ms-wmv video/mp2t"

if [ "$1" = "--uninstall" ]; then
  rm -f "$BIN/aurora" "$APPS/vlc.desktop"
  update-desktop-database "$APPS" 2>/dev/null || true
  echo "Removed launcher and desktop entry. Your library and settings are kept in $CFG."
  exit 0
fi

# VLC's engine (libvlc) and ffmpeg (thumbnails, durations) must exist on the machine.
python3 - <<'PY' || { echo "libvlc not found. Install VLC first (Debian/Ubuntu: sudo apt install vlc; Fedora: sudo dnf install vlc; Arch: sudo pacman -S vlc)."; exit 1; }
import ctypes.util, sys
sys.exit(0 if ctypes.util.find_library("vlc") else 1)
PY
command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null || { echo "ffmpeg/ffprobe not found. Install ffmpeg (sudo apt install ffmpeg)."; exit 1; }

# Qt 6.5+ needs libxcb-cursor on X11/XWayland; warn early instead of a cryptic "could not load the Qt platform plugin xcb".
ldconfig -p 2>/dev/null | grep -q 'libxcb-cursor' || echo "Warning: libxcb-cursor not found. If Aurora will not start, install it (Debian/Ubuntu: sudo apt install libxcb-cursor0; Fedora: sudo dnf install xcb-util-cursor; Arch: sudo pacman -S xcb-util-cursor)."

# Use the system Python: Conda/Miniconda Pythons ship an older glib that stops VLC loading its codecs.
PY=${PYTHON:-/usr/bin/python3}
[ -x "$PY" ] || PY=$(command -v python3)
if [ ! -x "$HERE/.venv/bin/python" ]; then
  "$PY" -m venv "$HERE/.venv" || { echo "python3-venv is missing (Debian/Ubuntu: sudo apt install python3-venv)."; exit 1; }
fi
"$HERE/.venv/bin/pip" install -q --upgrade pip
"$HERE/.venv/bin/pip" install -q -r "$HERE/requirements.txt"

mkdir -p "$BIN" "$APPS" "$CFG"
cat > "$BIN/aurora" <<LAUNCH
#!/bin/sh
exec "$HERE/.venv/bin/python" "$HERE/aurora.py" "\$@"
LAUNCH
chmod +x "$BIN/aurora"

cat > "$APPS/vlc.desktop" <<DESK
[Desktop Entry]
Version=1.0
Type=Application
Name=VLC media player
GenericName=Media player
Comment=Aurora front end on the VLC engine
Exec=$BIN/aurora %U
Icon=vlc
Terminal=false
Categories=AudioVideo;Player;Video;
MimeType=$(echo $MIMES | tr ' ' ';');
StartupWMClass=aurora.py
DESK
update-desktop-database "$APPS" 2>/dev/null || true
for m in $MIMES; do xdg-mime default vlc.desktop "$m" 2>/dev/null || true; done

# First install only: start from the saved settings, never overwrite yours.
[ -f "$CFG/settings.json" ] || cp "$HERE/defaults/settings.json" "$CFG/settings.json"

echo "Aurora installed. Run 'aurora' (or open any video). Add your folders in the library with Folders."
