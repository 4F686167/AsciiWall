#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
dry=0; fonts_only=0
for arg in "$@"; do
 case "$arg" in --dry-run) dry=1;; --fonts-only) fonts_only=1;; *) echo "Usage: bash install.sh [--dry-run] [--fonts-only]" >&2; exit 2;; esac
done
if command -v dnf >/dev/null; then
  column=2; cmd=(dnf install python3 python3-gobject gtk3 python3-cairo python3-numpy gtk-layer-shell mesa-libGL mesa-libEGL)
elif command -v pacman >/dev/null; then
  column=3; cmd=(pacman -S --needed python gtk3 python-gobject python-cairo python-numpy gtk-layer-shell mesa libglvnd)
elif command -v apt-get >/dev/null; then
  column=4; cmd=(apt-get install python3 python3-gi python3-gi-cairo python3-cairo python3-numpy gir1.2-gtk-3.0 gir1.2-gtklayershell-0.1 libgl1 libegl1)
elif command -v zypper >/dev/null; then
  column=5; cmd=(zypper install python3 python3-gobject python3-gobject-Gdk python3-cairo python3-numpy typelib-1_0-Gtk-3_0 typelib-1_0-GtkLayerShell-0_1 libGL1 libEGL1)
elif command -v xbps-install >/dev/null; then
  column=6; cmd=(xbps-install -S python3 python3-gobject python3-cairo python3-numpy gtk+3 gtk-layer-shell mesa libglvnd)
else
  echo 'Unsupported package manager. See MANUAL_ASCIIWALL.md for dependencies.' >&2; exit 1
fi
cmd+=(fontconfig git)
if (( ! fonts_only )); then printf 'Dependency command: '; printf '%q ' "${cmd[@]}"; printf '\n'; fi
if (( ! dry )); then
 if (( EUID == 0 )); then echo 'Run this installer as your normal user, not root.' >&2; exit 1; fi
 command -v sudo >/dev/null || { echo 'sudo is required.' >&2; exit 1; }
 if (( ! fonts_only )); then sudo "${cmd[@]}"; fi
fi
if ! command -v fc-list >/dev/null; then
 echo 'Fontconfig is unavailable; install fontconfig and rerun --fonts-only.'
 exit 0
fi
installed=$(fc-list -f '%{family}\n' | tr ',' '\n')
missing=(); packages=()
echo 'Checking recommended fonts...'
while IFS=$'\t' read -r -a fields; do
 name=${fields[0]}; pkg=${fields[column-1]}
 if grep -Fxiq -- "$name" <<< "$installed"; then printf '[ OK ] %s\n' "$name"; else
  printf '[MISS] %s (%s)\n' "$name" "$pkg"; missing+=("$name")
  if [[ ! " ${packages[*]} " == *" $pkg "* ]]; then packages+=("$pkg"); fi
 fi
done < font-support.tsv
if ((${#missing[@]})); then
 printf '%s recommended fonts are missing.\n' "${#missing[@]}"
 if (( dry )); then printf 'Candidate packages: %s\n' "${packages[*]}"; exit 0; fi
 answer=n
 if [[ -t 0 ]]; then read -r -p 'Install missing fonts from distribution repositories? [y/N]: ' answer || answer=n; fi
 if [[ $answer == [yY] || $answer == [yY][eE][sS] ]]; then
  case ${cmd[0]} in pacman) base=(pacman -S --needed);; xbps-install) base=(xbps-install -S);; *) base=("${cmd[0]}" install);; esac
  for pkg in "${packages[@]}"; do
   if ! sudo "${base[@]}" "$pkg"; then printf 'Optional package unavailable or installation failed: %s\n' "$pkg" >&2; fi
  done
  fc-cache -f || true
  installed=$(fc-list -f '%{family}\n' | tr ',' '\n')
  for name in "${missing[@]}"; do
   if ! grep -Fxiq -- "$name" <<< "$installed"; then printf 'Still unavailable: %s\n' "$name"; fi
  done
 else echo 'Optional fonts skipped.'; fi
fi
if (( ! dry && ! fonts_only )); then
 answer=n
 if [[ -t 0 ]]; then read -r -p 'Enable AsciiWall autostart on login? [y/N]: ' answer || answer=n; fi
 if [[ $answer == [yY] || $answer == [yY][eE][sS] ]]; then
  if ! python3 asciiwall_autostart.py enable; then echo 'Autostart setup failed; configure it in the Control Center.' >&2; fi
 fi
 python3 asciiwall_updates.py --register
 echo 'Dependencies installed. Run python3 asciiwall.py --doctor, then python3 asciiwall-gui.py.'
 echo 'GNOME Wayland does not support wlr-layer-shell; installing dependencies does not remove compositor limitations.'
fi
