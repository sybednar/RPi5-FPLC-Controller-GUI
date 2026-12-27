#!/bin/bash
# Installs the FPLC GUI and FPLC Analysis icons and launchers for the current
# user (desktop and menu). No sudo needed. Run from anywhere:
#   bash ~/RPi5-FPLC-Controller-GUI/icons/install_icons.sh
# The paths in Exec= of the two .desktop files are for the lab's GUI Pi
# (/home/sybednar/...); change them first if your install is elsewhere.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(dirname "$HERE")"
ICONS="$HOME/.local/share/icons/hicolor"
APPS="$HOME/.local/share/applications"
DESK="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
mkdir -p "$APPS" "$DESK" "$ICONS/scalable/apps"

install_one () {   # $1 icon name, $2 .desktop file in the repo, $3 name of the installed launcher
  cp "$HERE/svg/$1.svg" "$ICONS/scalable/apps/$1.svg"
  for s in 16 24 32 48 64 128 256 512; do
    mkdir -p "$ICONS/${s}x${s}/apps"
    cp "$HERE/png/$1-$s.png" "$ICONS/${s}x${s}/apps/$1.png"
  done
  # full icon path, so it shows without refreshing the icon cache
  sed "s|^Icon=.*|Icon=$ICONS/256x256/apps/$1.png|" "$REPO/$2" > "$APPS/$3"
  cp "$APPS/$3" "$DESK/$3"
  chmod +x "$DESK/$3"
}

install_one fplc-gui      gui/install/fplc_gui.desktop           fplc_gui.desktop
install_one fplc-analysis analysis/install/fplc_analysis.desktop fplc_analysis.desktop
gtk-update-icon-cache -f -t "$ICONS" >/dev/null 2>&1 || true
echo "Done: FPLC GUI and FPLC Analysis are on the desktop and in the menu."
