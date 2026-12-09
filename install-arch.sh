#!/usr/bin/env bash
set -euo pipefail

if ! command -v pacman >/dev/null 2>&1; then
  echo "Este instalador requer Arch Linux (pacman)." >&2
  exit 1
fi

sudo pacman -S --needed \
  python gtk3 python-gobject python-cairo python-numpy \
  gtk-layer-shell mesa libglvnd

echo
echo "Dependências instaladas. Na pasta do asciiwall, execute:"
echo "  chmod +x asciiwall.py"
echo "  ./asciiwall.py --doctor"
echo "  ./asciiwall.py"
echo
echo "Nota: GNOME/Mutter no Wayland não implementa wlr-layer-shell;"
echo "a instalação não elimina essa limitação do compositor."
