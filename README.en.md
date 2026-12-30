# airpods-linux

[Nederlands](README.md) · **English**

Controls for **Apple AirPods** on Linux, made for Linux Mint with Cinnamon (X11). The program is in Dutch on Dutch systems
and in English everywhere else, and uses the colours and buttons of your own theme.

![Window](afbeeldingen/window-en.png)

## What it does

- **A card** that appears when the AirPods connect, with the battery of the left and right earbud and the case.
- **Noise cancellation, transparency and off**, from the card, the panel or the window.
- **Pausing** when you take an earbud out, and resuming when you put it back. Everything also pauses when the AirPods
  disconnect or another device takes them over, so the speakers stay silent. This works for players Linux can control
  (MPRIS), such as Spotify and Firefox.
- **Stem**: one, two or three presses are pause, next or previous on this computer, as long as it was the last to use the
  AirPods.
- **Press and hold**: choose which modes to switch between and how long to hold.
- **Name, microphone and firmware**: rename the AirPods, choose which earbud's microphone to use and see the firmware
  version.
- **Sound level**: an estimated dB meter for what this computer plays. AirPods do not report a level themselves, so it can
  be off by 5 to 10 dB: an indication.
- **Hearing protection** (optional): when the estimated level goes above 80 dB, the volume is lowered. It is not raised
  again by itself.
- **Battery**: a panel icon and a notification at 20% and 10%.

![Card](afbeeldingen/card-en.png)

## What has been tested

Only the **first-generation AirPods Pro** have really been tested, on Linux Mint 22: battery, noise control, ear detection
and pausing when another device takes over. Not yet confirmed on real AirPods: stem presses, the press-and-hold settings,
the call profile with microphone, the microphone choice, renaming, the firmware version and optimized charging. Other models are included based on the protocol description.

## Installing

Pair the AirPods in your Bluetooth settings first. Then build and install the package:

    ./maak-deb.sh
    sudo apt install ./uit/airpods-linux_2.4.2_all.deb

Start **AirPods** from the menu afterwards. It starts by itself at login and after an update.

## Good to know

- **The case** only reports its battery while an earbud is inside. After that you see the last level and when it was read.
  Charging is derived from a rising level when needed.
- **Firefox does not pause?** Start the program from the menu, not from the terminal of a confined program.
- **Only calls, or no music after connecting?** Linux and the AirPods sometimes start connecting at the same time. The
  program then reconnects once by itself. If it keeps happening, set `ReconnectAttempts=0` under `[Policy]` in
  `/etc/bluetooth/main.conf` and restart Bluetooth with `sudo systemctl restart bluetooth`. This applies to all Bluetooth
  audio devices: Linux no longer reconnects them by itself after they drop out.
- **No sound** after connecting? WirePlumber may be stuck: `systemctl --user restart wireplumber`.
- Settings are in `~/.config/airpods-linux/`. The stem settings are stored in the AirPods themselves.
- The log of takeovers, pauses and stem presses is in `~/.cache/airpods-linux/logboek`.

## How it works

`src/airpods.py` follows BlueZ over D-Bus and opens Apple's control channel (L2CAP 0x1001). `src/protocol.py` translates the
messages. The protocol description comes from [LibrePods](https://github.com/kavishdevar/librepods) and
[apple-wireshark](https://github.com/pabloaul/apple-wireshark); no code was copied.

- `./controleer.sh pakket`: run all checks and build the package.
- `test/proefstart.sh <folder>`: start with simulated AirPods and take screenshots.
- `test/proef-update.sh`: simulate an update.

## Also by 3dhype

- [intuos4-linux](https://github.com/3dhype/intuos4-linux/blob/main/README.en.md): keys, ring and displays of the Wacom Intuos4
- [magicmouse-linux](https://github.com/3dhype/magicmouse-linux/blob/main/README.en.md): speed, scrolling and battery of the Apple Magic Mouse

## Licence

GPL-3.0 or later. Not made or endorsed by Apple. AirPods is a trademark of Apple Inc.
