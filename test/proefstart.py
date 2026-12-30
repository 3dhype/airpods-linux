# SPDX-License-Identifier: GPL-3.0-or-later
"""Start het programma met nagebootste AirPods en bewaart schermafdrukken.
Gebruik: proefstart.sh <map>. Raakt Bluetooth en je eigen instellingen niet aan."""
import os, signal, socket, sys
UIT = os.path.abspath(sys.argv[1])
os.environ['XDG_CONFIG_HOME'] = os.path.join(UIT, 'cfg')
os.environ['XDG_CACHE_HOME'] = os.path.join(UIT, 'cache')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import venster as v
from gi.repository import Gdk, GLib

h = bytes.fromhex
paar = []
v.ap.NA_GELUID = 0


def opener(mac):
    paar[:] = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    return paar[0]


class Nep(v.ap.AirPods):
    def start(self):
        self.toestand(False)
        for ms, doe in stappen:         # pas tellen als het programma draait
            GLib.timeout_add(ms, lambda d=doe: d() and False)

    def toestand(self, verbonden):
        self.verwerk({'/h': {'org.bluez.Adapter1': {'Powered': True, 'Address': '00:11:22:33:44:55'}},
                      '/h/p': {v.ap.APPARAAT: {'Address': '00:11:22:33:44:55', 'Alias': 'AirPods Pro', 'Paired': True,
                                               'Connected': verbonden, 'Modalias': 'bluetooth:v004Cp200EdC12C'}},
                      **({'/h/p/fd1': {v.ap.TRANSPORT: {'State': 'idle'}}} if verbonden else {})})


def foto(w, naam):
    g = w.get_window()
    Gdk.pixbuf_get_from_window(g, 0, 0, g.get_width(), g.get_height()).savev(os.path.join(UIT, naam), 'png', [], [])


def meld():
    for b in ('04000400040003 0201550201 0401120201 08013c0101', '0400040006000001', '0400040009000d02000000',
              '0400040009001a06000000', '0400040009001b02000000', '0400040009001700000000', '0400040009001801000000', '0400040009000100000000',
              '040004001d0002ed000400' + b'AirPods Pro\0A2084\0Apple Inc.\0NEP\x006F21\x006F21\0'.hex()):
        paar[1].send(h(b))


a = Nep(dict(v.ap.STANDAARD, bescherming=True), opener=opener, uitvoer=lambda m: False)
app = v.App(a, 'nl.dhype.AirpodsProef')
stappen = [(300, lambda: a.toestand(True)), (900, meld), (2300, lambda: foto(app.kaart, 'kaart.png')),
           (2400, lambda: paar[1].send(h('04000400040003 0201550201 0401120201 0801000401'))),
           (2500, app.toon), (3330, lambda: foto(app.venster, 'venster.png')),
           (3290, lambda: (app.meter.stop(), app.venster.toon_db(float(os.environ.get('DB', 57))))),
           (3340, lambda: app.venster.bladen.set_visible_child_name('meer')), (3850, lambda: foto(app.venster, 'meer.png')),
           (3853, lambda: app.venster.bladen.set_visible_child_name('algemeen')),
           (4360, lambda: foto(app.venster, 'algemeen.png')),
           (4370, lambda: app.venster.bladen.set_visible_child_name('hoofd')),
           (4400, lambda: (setattr(a, 'fout', 'sleutel'), a.toestand(False))),
           (4950, lambda: foto(app.venster, 'verlopen.png')), (5000, lambda: a.toestand(True)),
           (5400, lambda: a.ontvang(h('040004000e0055443322110002'))),
           (5500, lambda: os.kill(os.getpid(), signal.SIGTERM))]
app.run(['proef', '--achtergrond'])
paar[1].settimeout(1)
laatste = None
while (d := paar[1].recv(99)):
    laatste = d
print('steel teruggegeven:', laatste == v.p.opdracht(v.p.STEELDOOR, 0))
