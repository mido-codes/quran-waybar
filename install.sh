#!/usr/bin/env bash
# quran-waybar installer (user-level, no root needed)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="${PREFIX:-$HOME/.local/bin}"
APPS_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
TARGET="$BIN_DIR/quran.py"

say() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[!]\033[0m %s\n' "$*" >&2; }

missing=0
for cmd in python3 mpv fuzzel notify-send; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
        warn "missing dependency: $cmd"
        missing=1
    fi
done
if [ "$missing" -eq 1 ]; then
    cat >&2 <<'EOF'
Please install the missing packages first (Arch/CachyOS):
  sudo pacman -S python mpv fuzzel libnotify
Optional: waybar (status pill)
EOF
    exit 1
fi

mkdir -p "$BIN_DIR" "$APPS_DIR"
install -m755 "$SCRIPT_DIR/quran.py" "$TARGET"
say "installed $TARGET"

ICON_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/icons"
mkdir -p "$ICON_DIR"
install -m644 "$SCRIPT_DIR/assets/icon.png" "$ICON_DIR/quran-waybar.png"
say "installed $ICON_DIR/quran-waybar.png"

sed -e "s|@EXEC@|$TARGET|g" -e "s|@ICON@|$ICON_DIR/quran-waybar.png|g" \
    "$SCRIPT_DIR/contrib/quran-player.desktop" > "$APPS_DIR/quran-player.desktop"
say "installed $APPS_DIR/quran-player.desktop"

cat <<EOF

Done! Next steps:

1) Launcher / keybinding
   - Picker:          $TARGET pick
   - Controls:        $TARGET toggle | stop | vol up | vol down
   - MangoWM: add to ~/.config/mango/mango/keymaps.conf:
       bind=SUPER+SHIFT,Q,spawn_shell,$TARGET pick
     and reload: mmsg dispatch reload_config
   - Other compositors: bind a key to "$TARGET pick"
   - "Quran" also shows up in fuzzel/rofi via the desktop entry.

2) Waybar module (optional)
   - Add "custom/quran" to "modules-right" in ~/.config/waybar/config.jsonc
   - Copy the custom/quran block from contrib/waybar/config.jsonc
   - Append contrib/waybar/style.css to ~/.config/waybar/style.css
   - Reload waybar: pkill -USR2 -x waybar

Controls in Waybar:
   left click  play/pause (opens picker when idle)
   right click stop
   scroll      volume up/down
EOF
