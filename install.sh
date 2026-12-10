#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if command -v dnf >/dev/null; then
  cmd=(dnf install python3 python3-gobject gtk3 python3-cairo python3-numpy gtk-layer-shell mesa-libGL mesa-libEGL)
elif command -v pacman >/dev/null; then
  cmd=(pacman -S --needed python gtk3 python-gobject python-cairo python-numpy gtk-layer-shell mesa libglvnd)
elif command -v apt-get >/dev/null; then
  cmd=(apt-get install python3 python3-gi python3-gi-cairo python3-cairo python3-numpy gir1.2-gtk-3.0 gir1.2-gtklayershell-0.1 libgl1 libegl1)
elif command -v zypper >/dev/null; then
  cmd=(zypper install python3 python3-gobject python3-gobject-Gdk python3-cairo python3-numpy typelib-1_0-Gtk-3_0 typelib-1_0-GtkLayerShell-0_1 libGL1 libEGL1)
elif command -v xbps-install >/dev/null; then
  cmd=(xbps-install -S python3 python3-gobject python3-cairo python3-numpy gtk+3 gtk-layer-shell mesa libglvnd)
else
  echo 'Unsupported package manager. See MANUAL_ASCIIWALL.md for dependencies.' >&2; exit 1
fi
printf 'Dependency command: '; printf '%q ' "${cmd[@]}"; printf '\n'
if [[ ${1:-} == --dry-run ]]; then exit 0; fi
if [[ $# != 0 ]]; then echo 'Usage: bash install.sh [--dry-run]' >&2; exit 2; fi
if (( EUID == 0 )); then echo "Run this installer as your normal user, not root." >&2; exit 1; fi
command -v sudo >/dev/null || { echo 'sudo is required for dependency installation.' >&2; exit 1; }
sudo "${cmd[@]}"
echo 'Dependencies installed. Run python3 asciiwall.py --doctor, then python3 asciiwall-gui.py.'
echo 'GNOME Wayland does not support wlr-layer-shell; installing dependencies does not remove compositor limitations.'
