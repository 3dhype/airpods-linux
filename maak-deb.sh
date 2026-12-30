#!/bin/sh
# Bouwt airpods-linux_<versie>_all.deb in de map uit/
set -eu
VERSIE=2.2.1     # ook bijwerken: pakket/changelog
cd "$(dirname "$0")"
D=$(mktemp -d); trap 'rm -rf "$D"' EXIT
chmod 755 "$D"
L=$D/usr/share/airpods-linux
install -Dm755 -t "$L" src/venster.py
install -Dm644 -t "$L" src/airpods.py src/protocol.py src/tekening.py src/taal.py src/meter.py
install -d "$D/usr/bin" "$D/DEBIAN"
printf '#!/bin/sh\nexec /usr/bin/python3 /usr/share/airpods-linux/venster.py "$@"\n' > "$D/usr/bin/airpods-linux"
chmod 755 "$D/usr/bin/airpods-linux"
install -Dm644 pakket/airpods-linux-autostart.desktop "$D/etc/xdg/autostart/airpods-linux.desktop"
install -Dm644 pakket/airpods-linux.desktop "$D/usr/share/applications/airpods-linux.desktop"
install -Dm644 pakket/copyright "$D/usr/share/doc/airpods-linux/copyright"
gzip -9nc pakket/changelog > "$D/usr/share/doc/airpods-linux/changelog.gz"
chmod 644 "$D/usr/share/doc/airpods-linux/changelog.gz"
echo /etc/xdg/autostart/airpods-linux.desktop > "$D/DEBIAN/conffiles"
cat > "$D/DEBIAN/control" <<C
Package: airpods-linux
Version: $VERSIE
Architecture: all
Maintainer: 3dhype <noreply@example.invalid>
Installed-Size: $(du -sk "$D/usr" | cut -f1)
Depends: python3 (>= 3.8), python3-gi, python3-gi-cairo, gir1.2-gtk-3.0, bluez, pulseaudio-utils, python3-numpy
Recommends: gir1.2-xapp-1.0
Section: utils
Priority: optional
Description: battery, noise control and settings for Apple AirPods
 A panel icon, connection card and settings window in English and Dutch for
 AirPods: battery of both earbuds and the case, noise cancellation and
 transparency, pausing music when an earbud is taken out, and the
 press-and-hold settings of the stem.
 Not made or endorsed by Apple.
C
mkdir -p uit
dpkg-deb --root-owner-group -b "$D" "uit/airpods-linux_${VERSIE}_all.deb"
