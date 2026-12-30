# SPDX-License-Identifier: GPL-3.0-or-later
"""Schat hoe hard het geluid in de oortjes is, in dB(A).

AirPods geven zelf geen geluidsniveau door. We meten daarom het geluid dat deze computer naar ze stuurt, wegen het
zoals het oor (A-weging) en tellen het volume erbij. Het is een schatting: hoe hard de oortjes precies spelen, hangt
ook af van hoe ze zitten en van de volumeregeling in de oortjes zelf.
"""
import collections, json, os, select, subprocess, threading, time
from gi.repository import GLib

# Geluidsdruk bij vol signaal en vol volume. In de EU mag een speler met oortjes hooguit 100 dB(A) halen met
# testgeluid van ongeveer -10 dB onder vol signaal (EN 50332); daar komt deze 110 vandaan.
VOL = 110
LAAG, HOOG = 20, 110                    # bereik van de meter
HARD, TE_HARD = 80, 90                  # vanaf 80 dB(A) raadt de WHO aan de luistertijd te beperken
TEMPO, BLOK = 48000, 4800               # tien metingen per seconde


def a_weging(f):
    """A-weging als vermogensfactor per frequentie (IEC 61672)."""
    f2 = f * f
    ra = 12194 ** 2 * f2 * f2 / ((f2 + 20.6 ** 2) * ((f2 + 107.7 ** 2) * (f2 + 737.9 ** 2)) ** .5 * (f2 + 12194 ** 2))
    return (ra * 1.2589) ** 2


def vermogen(blok):
    """A-gewogen vermogen van het hardste oor; blok is een reeks (n, 2) tussen -1 en 1."""
    import numpy as np
    n = len(blok)
    venster = np.hanning(n)[:, None]
    p = np.abs(np.fft.rfft(blok * venster, axis=0)) ** 2 * 2 / (n * (venster ** 2).sum())
    return float((p * a_weging(np.fft.rfftfreq(n, 1 / TEMPO))[:, None]).sum(axis=0).max())


def niveau(p, volume_db):
    """Geschatte dB(A) in het oor, of None als het stil is."""
    import math
    if p <= 0 or volume_db == float('-inf'):
        return None
    db = VOL + 10 * math.log10(p) + volume_db
    return db if db >= LAAG else None


def zone(db):
    return 'goed' if db < HARD else 'hard' if db < TE_HARD else 'te hard'


def uitvoer(sinks, mac):
    """(naam, volume in dB) van de geluidsuitvoer van de AirPods, of None. sinks komt van pactl."""
    for s in sinks:
        if mac.replace(':', '_') in s.get('name', '').replace(':', '_'):
            if s.get('mute'):
                return s['name'], float('-inf')
            if s.get('properties', {}).get('monitor.channel-volumes') == 'true':
                return s['name'], 0.        # het volume zit al in de meting
            db = []
            for v in s.get('volume', {}).values():
                try:
                    db.append(float(v['db'].split()[0].replace(',', '.')))
                except (KeyError, ValueError):
                    db.append(float('-inf'))
            return s['name'], max(db, default=0.)
    return None


class Begrenzer:
    """Gehoorbescherming: zegt hoeveel dB het volume omlaag moet om onder HARD te blijven.

    Kijkt naar het gemiddelde van drie seconden, zodat één klap het volume niet omlaag haalt. Is het echt te hard,
    dan grijpt hij al na een halve seconde in. Hij zet het volume nooit vanzelf weer harder."""
    LANG, KORT = 30, 5              # aantal metingen, tien per seconde
    MARGE = 1

    def __init__(self):
        self.rij = collections.deque(maxlen=self.LANG)

    def nieuw(self, p, volume_db):
        self.rij.append(p)
        for n, grens in ((self.KORT, TE_HARD), (self.LANG, HARD)):
            if len(self.rij) >= n:
                db = niveau(sum(list(self.rij)[-n:]) / n, volume_db)
                if db is not None and db >= grens:
                    self.rij.clear()
                    return db - HARD + self.MARGE
        return None


class Meter:
    """Meet zolang hij aanstaat en geeft tien keer per seconde klaar(dB of None) door.
    Zolang bescherm() waar is, houdt hij het volume onder de grens en meldt dat met verlaagd(dB)."""
    def __init__(self, klaar, pactl, bescherm=lambda: False, verlaagd=lambda db: None):
        self.klaar, self.pactl, self.bescherm, self.verlaagd = klaar, pactl, bescherm, verlaagd
        self.stop_nu = None

    def start(self, mac):
        self.stop()
        self.stop_nu = threading.Event()
        threading.Thread(target=self._werk, args=(mac, self.stop_nu), daemon=True).start()

    def stop(self):
        if self.stop_nu:
            self.stop_nu.set()
            self.stop_nu = None

    def _meld(self, stop, db):
        GLib.idle_add(lambda: (None if stop.is_set() else self.klaar(db)) and False)

    def _uitvoer(self, mac):
        try:
            return uitvoer(json.loads(self.pactl('-f', 'json', 'list', 'sinks') or '[]'), mac)
        except ValueError:
            return None

    def _werk(self, mac, stop):
        while not stop.is_set():
            doel = self._uitvoer(mac)
            if doel:
                self._meet(mac, stop, *doel)
            self._meld(stop, None)
            stop.wait(3)

    def _meet(self, mac, stop, naam, volume):
        try:
            import numpy as np
            # passief: de meter houdt de AirPods niet wakker en neemt ze dus niet in beslag voor een ander apparaat;
            # niet verplaatsen: valt de uitvoer weg, dan nooit doorgaan op bijvoorbeeld de microfoon
            opname = subprocess.Popen(
                ['parec', '-d', naam + '.monitor', '--format=float32le', '--rate=%d' % TEMPO, '--channels=2',
                 '--latency-msec=100', '--client-name=airpods-linux', '--property=node.passive=true',
                 '--property=node.dont-reconnect=true'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except (ImportError, OSError):
            stop.wait(30)
            return
        buffer, glad, gekeken, stil, begrenzer = b'', 0., time.monotonic(), True, Begrenzer()
        try:
            while not stop.is_set():
                # het volume kan veranderen zolang er iets speelt; bij stilte is af en toe kijken genoeg
                if time.monotonic() - gekeken > (10 if stil else 1):
                    gekeken, doel = time.monotonic(), self._uitvoer(mac)
                    if not doel or doel[0] != naam:
                        return
                    volume = doel[1]
                if not select.select([opname.stdout], [], [], .5)[0]:
                    buffer, glad = b'', 0.
                    if not stil:
                        self._meld(stop, None)      # er speelt niets meer
                    stil = True
                    continue
                if stil:
                    stil, gekeken, begrenzer = False, 0., Begrenzer()
                    continue                        # eerst het volume van nu ophalen
                d = os.read(opname.stdout.fileno(), 65536)
                if not d:
                    return
                buffer += d
                while len(buffer) >= BLOK * 8:
                    p = vermogen(np.frombuffer(buffer[:BLOK * 8], '<f4').reshape(-1, 2))
                    buffer = buffer[BLOK * 8:]
                    glad = p if not glad else glad * .85 + p * .15          # rustige wijzer, ongeveer een seconde
                    te_veel = begrenzer.nieuw(p, volume) if self.bescherm() else None
                    if te_veel and self.pactl('set-sink-volume', naam, '-%.1fdB' % te_veel) is not None:
                        gekeken = 0.                # meteen het nieuwe volume lezen
                        volume -= te_veel
                        GLib.idle_add(lambda d=te_veel: self.verlaagd(d) and False)
                    self._meld(stop, niveau(glad, volume))
        finally:
            opname.kill()
            opname.wait()
