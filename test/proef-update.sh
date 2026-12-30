#!/bin/sh
# Bootst een update na: draait een kopie, vervangt de bestanden zoals dpkg en kijkt of het programma herstart.
# Zonder systeembus, dus je echte AirPods blijven erbuiten.
[ "${1:-}" = binnen ] || exec xvfb-run -a dbus-run-session --config-file="$(dirname "$0")/bus.conf" -- "$0" binnen "$(cd "$(dirname "$0")/.." && pwd)"
D=$(mktemp -d); trap 'kill $P 2>/dev/null; rm -rf "$D"' EXIT
export XDG_CACHE_HOME="$D/cache" XDG_CONFIG_HOME="$D/cfg" DBUS_SYSTEM_BUS_ADDRESS=unix:path=/nergens PYTHONDONTWRITEBYTECODE=1
cp -r "$2/src" "$D/app"; rm -rf "$D/app/__pycache__"
vervang() { for f in "$D"/app/*.py; do cp "$f" "$f.dpkg-new"; done; [ -z "${1:-}" ] || echo "$1" >> "$D/app/taal.py.dpkg-new"
            for f in "$D"/app/*.py; do mv "$f.dpkg-new" "$f"; done; }
toestand() { tr '\0' ' ' < /proc/$P/cmdline | sed 's/.*venster.py//'; }
python3 "$D/app/venster.py" --achtergrond 2>/dev/null & P=$!
sleep 1.5; echo "start:       $(toestand)"
vervang; sleep 5; echo "na update:   $(toestand)"; A=$(toestand)
python3 "$D/app/venster.py" 2>/dev/null; sleep .5                  # opent het venster van het draaiende programma
vervang; sleep 5; echo "met venster: $(toestand)"; B=$(toestand)
vervang 'dit is ( kapot'; sleep 5; echo "kapotte versie: $(kill -0 $P && echo draait door)"
sed 's/^/  | /' "$D/cache/airpods-linux/logboek"
[ "$A" = " --bijgewerkt --achtergrond " ] && [ "$B" = " --bijgewerkt " ] && kill -0 $P && echo GOED || { echo MIS; exit 1; }
