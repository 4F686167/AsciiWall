#!/usr/bin/env bash
set -euo pipefail

if ! command -v dnf >/dev/null 2>&1; then
  echo "Este instalador requer Fedora (dnf)." >&2
  exit 1
fi

sudo dnf install -y \
  python3 python3-gobject gtk3 python3-cairo python3-numpy \
  gtk-layer-shell mesa-libGL mesa-libEGL

echo
echo "Dependências instaladas. Na pasta do asciiwall, execute:"
echo "  chmod +x asciiwall.py"
echo "  ./asciiwall.py --doctor"
echo "  ./asciiwall.py"
echo
echo "Nota: GNOME/Mutter no Wayland não implementa wlr-layer-shell;"
echo "a instalação não elimina essa limitação do compositor."
