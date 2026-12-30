#!/bin/sh
# Proefstart op een onzichtbaar scherm; schermafdrukken komen in <map>.
[ -d "${1:-}" ] || { echo "Gebruik: $0 <map>"; exit 2; }
cd "$(dirname "$0")" || exit 2
PYTHONDONTWRITEBYTECODE=1 timeout 30 xvfb-run -a -s '-screen 0 1280x1024x24' \
    dbus-run-session --config-file=bus.conf -- python3 proefstart.py "$1"
