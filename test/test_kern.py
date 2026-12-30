# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests met nagebootste AirPods; raakt Bluetooth, muziek en instellingen niet aan."""
import ast, errno, math, os, socket, sys, tempfile, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from gi.repository import GLib
import airpods as ap, meter as mt, protocol as p, taal

ap.LOGBOEK = os.devnull
ap.DOOSJES = os.path.join(tempfile.mkdtemp(), 'doosjes.json')

ap.NA_GELUID = ap.ZONDER_GELUID = 0      # niet wachten, behalve in de tests die daarover gaan

h = bytes.fromhex
MAC = '00:11:22:33:44:55'
ACCU = '04000400040003 0201640201 0401630101 0801110201'


def bluez(verbonden=True, modalias='bluetooth:v004Cp200EdC12C', gekoppeld=True):
    return {'/hci0': {'org.bluez.Adapter1': {'Powered': True, 'Address': 'AA:BB:CC:00:00:01'}},
            '/hci0/muis': {ap.APPARAAT: {'Address': 'x', 'Paired': True, 'Connected': True,
                                         'Modalias': 'bluetooth:v004Cp0269d0100'}},
            '/hci0/pods': {ap.APPARAAT: {'Address': MAC, 'Alias': 'Proef', 'Paired': gekoppeld,
                                         'Connected': verbonden, 'Modalias': modalias}}}


def draai(tot, grens=3):
    eind = time.time() + grens
    while not tot() and time.time() < eind:
        GLib.MainContext.default().iteration(False) or time.sleep(.005)
    return tot()


class NepSpelers:
    def __init__(self):
        self.log = []

    def pauze(self, onthoud=True):
        self.log.append('pauze' if onthoud else 'stil')

    def verder(self):
        self.log.append('verder')

    def steel(self, druk):
        self.log.append(druk)


class Protocol(unittest.TestCase):
    def test_accu(self):
        self.assertEqual(p.lees(h(ACCU)),
                         ('accu', {'rechts': (100, False), 'links': (99, True), 'doosje': (17, False)}))
        self.assertEqual(p.lees(h('04000400040001 0801000401')), ('accu', {'doosje': None}))

    def test_slim_laden(self):
        self.assertEqual(p.lees(h('04000400040002 0201500501 0801500301')),
                         ('accu', {'rechts': (80, True), 'doosje': (80, False)}))

    def test_firmware(self):
        kop, rest = h('040004001d0002ed000400'), [b'Proef', b'A2084', b'Apple Inc.', b'NEP123']
        bericht = kop + b'\0'.join(rest + [b'6F21', b'6F21', b'1.0.0', b''])
        self.assertEqual(p.lees(bericht), ('info', ('Proef', '6F21')))
        for d in (kop, kop + b'\0'.join(rest + [b'6F']), kop + b'\0'.join(rest + [b'', b'', b'']),
                  kop + b'\0'.join(rest + [b'\xff\x01', b'', b''])):
            self.assertIsNone(p.lees(d))

    def test_kapotte_berichten(self):
        heel = h(ACCU)
        for n in range(len(heel)):
            self.assertIsNone(p.lees(heel[:n]))
        for d in (b'\xff' * 40, h('04000400040000'), h('0400040004ff000000')):
            self.assertIsNone(p.lees(d))

    def test_opdracht(self):
        self.assertEqual(p.opdracht(p.STAND, p.RUIS), h('0400040009000d02000000'))
        self.assertEqual(p.lees(p.opdracht(p.STAND, p.RUIS)), ('instelling', (p.STAND, p.RUIS)))

    def test_model(self):
        self.assertEqual(p.model('bluetooth:v004Cp200EdC12C'), 0x200E)
        for m in (None, '', 'bluetooth:v004Cp0269d0100', 'usb:v004Cp200Ed0', 'bluetooth:v004Cpzzzz'):
            self.assertIsNone(p.model(m))
        self.assertNotIn(p.ADAPTIEF, p.MODELLEN[0x200E][1])

    def test_oorstop(self):
        def reeks(*r):
            o = p.Oorstop()
            return [o.nieuw(x) for x in r]
        beide, een, geen = (0, 0), (0, 1), (2, 2)
        self.assertEqual(reeks(beide, een, beide), [None, 'pauze', 'verder'])
        self.assertEqual(reeks(beide, een, geen, een, beide), [None, 'pauze', 'pauze', None, 'verder'])
        self.assertEqual(reeks(een, geen, een), [None, 'pauze', 'verder'])
        self.assertEqual(reeks(geen, een, beide), [None, None, None])


class Kanaal(unittest.TestCase):
    def setUp(self):
        self.anders, self.opens, self.fouten = None, 0, []
        self.a = ap.AirPods(dict(ap.STANDAARD), opener=self.open, spelers=NepSpelers(), uitvoer=lambda m: True)

    def tearDown(self):
        self.a.sluit()
        if self.anders:
            self.anders.close()

    def open(self, mac):
        self.opens += 1
        if self.fouten:
            raise OSError(self.fouten.pop(0), 'nep')
        eigen, self.anders = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.anders.settimeout(1)
        return eigen

    def verbind(self):
        self.a.verwerk(bluez())
        self.assertTrue(draai(lambda: self.a.kanaal))

    def test_handdruk_en_stand(self):
        self.verbind()
        self.assertEqual(self.anders.recv(99), p.HANDDRUK)
        draai(lambda: False, .6)
        self.assertEqual(self.anders.recv(99), p.MELDINGEN)     # Pro 1: geen EXTRA ertussen
        self.a.zet(p.STAND, p.TRANSPARANT)
        self.assertEqual(self.anders.recv(99), h('0400040009000d03000000'))
        self.anders.send(p.opdracht(p.STAND, p.RUIS))           # gewisseld met de steel
        self.assertTrue(draai(lambda: self.a.waarden.get(p.STAND) == p.RUIS))

    def test_microfoon_en_firmware(self):
        self.verbind()
        self.anders.recv(99)
        self.a.zet(p.MICROFOON, p.MIC_LINKS)
        self.assertEqual(self.anders.recv(99), h('0400040009000102000000'))
        self.a.ontvang(h('0400040009000101000000'))
        self.assertEqual(self.a.waarden[p.MICROFOON], p.MIC_RECHTS)
        self.a.ontvang(h('040004001d0002ed000400') + b'a\0b\0c\0d\x006F21\x006F21\0')
        self.assertEqual(self.a.firmware, '6F21')
        self.a.verwerk(bluez(verbonden=False))
        self.assertIsNone(self.a.firmware)

    def test_hernoemen(self):
        self.verbind()
        self.anders.recv(99)
        for zelfde in ('', '  ', 'Proef'):
            self.a.hernoem(zelfde)
        self.a.hernoem('  Oré  2 ')
        self.assertEqual(self.anders.recv(99), h('040004001a00010600') + 'Oré 2'.encode())
        self.assertEqual(self.a.naam, 'Oré 2')

    def test_accu_en_plek(self):
        self.a.ontvang(h(ACCU))
        self.a.ontvang(h('0400040006000001'))
        self.assertEqual(self.a.laagste(), (99, True))
        self.assertEqual((self.a.plek('rechts'), self.a.plek('links')), (p.IN_OOR, p.UIT_OOR))
        self.a.ontvang(h('04000400040003 0201640201 0401630201 0801000401'))

    def test_doosje_onthouden(self):
        self.verbind()
        self.assertIsNone(self.a.doosje_eerder())
        self.a.ontvang(h(ACCU))
        self.assertIsNone(self.a.doosje_eerder())               # nu bekend, dus niet 'eerder'
        self.a.ontvang(h('04000400040003 0201640201 0401630201 0801000401'))
        self.assertEqual(self.a.doosje_eerder()[0], 17)
        self.a.verwerk(bluez(verbonden=False))
        self.assertEqual(self.a.doosje_eerder()[0], 17)         # ook na het verbreken
        self.assertEqual(ap.lees_doosjes()[MAC][0], 17)         # en na een herstart
        self.assertFalse(self.a.doosje_eerder()[2])
        self.a.ontvang(h('04000400040001 0801110101'))          # aan de lader, zelfde percentage
        self.assertTrue(ap.lees_doosjes()[MAC][2])
        with open(ap.DOOSJES, 'w') as f:
            f.write('{"%s": [53, 1.5]}' % MAC)                  # bestand van 1.4.0
        self.assertEqual(ap.lees_doosjes(), {MAC: (53, 1.5, False)})
        with open(ap.DOOSJES, 'w') as f:
            f.write('{"x": 3}')
        self.assertEqual(ap.lees_doosjes(), {})
        os.remove(ap.DOOSJES)

    def test_doosje_laadt_afgeleid(self):
        # echte berichten van de eerste AirPods Pro, met het doosje aan de lader: status 02 is 'laadt niet'
        self.verbind()
        self.a.doosjes[MAC] = (53, time.time() - 161, False)
        self.a.ontvang(h('04000400040003 0201560201 0401580101 0801370201'))
        self.assertEqual(self.a.accu['doosje'], (55, True))
        self.a.ontvang(h('04000400040003 0201560201 0401580101 0801000401'))
        self.assertTrue(self.a.doosje_eerder()[2])
        self.a.ontvang(h('04000400040003 0201560201 0401580101 0801360201'))    # daalt: van de lader
        self.assertEqual(self.a.accu['doosje'], (54, False))
        os.remove(ap.DOOSJES)

    def test_doosje_laadt_regels(self):
        f = ap.doosje_laadt
        self.assertEqual(f(None, 50, False, 9999, 0), (False, 0))
        self.assertEqual(f((50, 9000, False), 50, False, 9999, 9500), (True, 9500))     # net nog gestegen
        self.assertEqual(f((50, 9000, False), 50, False, 9999, 9300), (False, 9300))    # tien minuten niets
        self.assertEqual(f((50, 8000, False), 80, False, 9999, 0), (False, 0))          # te lang geleden
        self.assertEqual(f((50, 9000, False), 50, True, 9999, 0), (True, 0))            # nieuwer model meldt het zelf

    def test_melding_een_keer(self):
        gemeld = []
        self.a.connect('accu-laag', lambda _, n: gemeld.append(n))
        for n in (30, 20, 19, 10, 9, 60, 20):
            self.a.ontvang(h('04000400040001 0401%02x0201' % n))
        self.assertEqual(gemeld, [20, 10, 20])

    def test_pauze(self):
        for o in ('0000', '0001', '0000'):
            self.a.ontvang(h('040004000600' + o))
            draai(lambda: False, .05)
        self.assertEqual(self.a.spelers.log, ['pauze', 'verder'])

    def test_pauze_uit(self):
        self.a.s['oorstop'] = False
        for o in ('0000', '0001'):
            self.a.ontvang(h('040004000600' + o))
        draai(lambda: False, .05)
        self.assertEqual(self.a.spelers.log, [])

    def test_eigen_keuze_opnieuw_gezet(self):
        self.a.s['houdstanden'] = 7
        self.verbind()
        draai(lambda: False, 1.1)
        self.assertEqual([self.anders.recv(99) for _ in range(4)],
                         [p.HANDDRUK, p.MELDINGEN, p.opdracht(p.STEELDOOR, 0), h('0400040009001a07000000')])

    def test_steel_volgt_gebruik(self):
        hier, daar = '040004000e00010000ccbbaa', '040004000e00665544332211'
        druk, door = h('0400040019000501'), lambda n: p.opdracht(p.STEELDOOR, n)
        self.verbind()
        draai(lambda: False, .8)
        for _ in range(3):
            self.anders.recv(99)
        self.a.ontvang(druk)                            # nog niets gespeeld: niet voor ons
        self.a.ontvang(h(hier + '02'))
        self.assertEqual(self.anders.recv(99), door(7))
        self.a.ontvang(h(hier + '00'))                  # gepauzeerd: blijft van ons, zodat hervatten kan
        self.a.ontvang(druk)
        self.a.ontvang(h(daar + '02'))                  # iPhone gaat spelen
        self.assertEqual(self.anders.recv(99), door(0))
        self.a.ontvang(druk)
        self.a.ontvang(h(hier + '02'))
        self.assertEqual(self.anders.recv(99), door(7))
        self.a.ontvang(h(hier + '01'))                  # bellen: steel neemt op
        self.assertEqual(self.anders.recv(99), door(0))
        self.a.ontvang(h(hier + '02'))
        self.assertEqual(self.anders.recv(99), door(7))
        draai(lambda: False, .05)
        # één druk was voor ons, en bij de overname door de iPhone hoort een pauze (volgorde: aparte draden)
        self.assertCountEqual(self.a.spelers.log, [p.EENMAAL, 'stil'])
        self.a.sluit()                                  # netjes teruggeven bij afsluiten
        self.assertEqual(self.anders.recv(99), door(0))

    def signaal(self, wat, pad, soort, *waarden):
        self.a.wacht_vernieuw = 1           # het bijwerken zelf hoort niet bij deze test
        self.a._signaal(None, None, pad, None, wat, GLib.Variant(soort, waarden))

    def transport(self, stand):
        self.signaal('PropertiesChanged', '/hci0/pods/fd4', '(sa{sv}as)', ap.TRANSPORT,
                     {'State': GLib.Variant('s', stand)}, [])

    def transport_weg(self, pad='/hci0/pods/fd4'):
        self.signaal('InterfacesRemoved', '/', '(oas)', pad, [ap.TRANSPORT])

    def log(self):
        draai(lambda: False, .05)
        uit, self.a.spelers.log = self.a.spelers.log, []
        return uit

    def met_geluid(self):
        return dict(bluez(), **{'/hci0/pods/fd4': {ap.TRANSPORT: {'State': 'idle'}}})

    def tijden(self, na=0, zonder=0, controle=9):
        namen = 'NA_GELUID', 'ZONDER_GELUID', 'CONTROLE', 'RUST', 'TUSSEN', 'NA_HERSTEL'
        oud = [getattr(ap, n) for n in namen]
        self.addCleanup(lambda: [setattr(ap, n, v) for n, v in zip(namen, oud)])
        for n, v in zip(namen, (na, zonder, controle, .02, .02, .05)):
            setattr(ap, n, v)
        proef = self

        class Bus:
            """Doet na wat BlueZ op Connect en Disconnect antwoordt."""
            log, fouten = [], []

            def call(self, *a):
                klaar, wat = a[-1], a[3]
                if wat == 'GetManagedObjects':
                    return
                self.log.append(wat)

                def antwoord():
                    self.fout = self.fouten.pop(0) if wat == 'Connect' and self.fouten else None
                    if not self.fout:
                        proef.a.verwerk(bluez(verbonden=False) if wat == 'Disconnect' else proef.met_geluid())
                    klaar(self, None)
                GLib.timeout_add(10, lambda: antwoord() and False)

            def call_finish(self, r):
                if self.fout:
                    raise GLib.Error(self.fout)
        Bus.log, Bus.fouten = [], []
        self.a.bus = Bus()
        return self.a.bus

    def test_kanaal_wacht_op_geluid(self):
        self.tijden(zonder=.5)
        self.a.verwerk(bluez())
        draai(lambda: False, .3)
        self.assertEqual(self.opens, 0)
        self.a.verwerk(self.met_geluid())
        self.assertTrue(draai(lambda: self.a.kanaal, .2))
        self.a.verwerk(bluez(verbonden=False))
        self.a.verwerk(bluez())                         # komt het geluid niet, dan toch openen
        self.assertTrue(draai(lambda: self.a.kanaal, 1))
        self.assertEqual(self.opens, 2)

    def dubbel(self):
        return dict(self.met_geluid(), **{'/hci0/pods/sep1/fd5': {ap.TRANSPORT: {'State': 'idle'}}})

    def test_herstel_dubbel_kanaal(self):
        bus = self.tijden(controle=.2)
        bus.fouten += ['br-connection-page-timeout']            # eerste poging mislukt vaak
        self.a.verwerk(self.dubbel())
        self.assertTrue(draai(lambda: self.a.herstelt, 1))
        self.assertTrue(draai(lambda: not self.a.herstelt, 2))
        self.assertEqual(bus.log, ['Disconnect', 'Connect', 'Connect'])
        self.assertEqual(self.log(), ['pauze', 'verder'])
        self.assertTrue(self.a.verbonden and not self.a.bezig)
        self.a.verwerk(self.dubbel())                           # meteen weer mis: niet blijven herhalen
        draai(lambda: False, .5)
        self.assertEqual(len(bus.log), 3)

    def test_herstel_alleen_bellen(self):
        bus = self.tijden(controle=.1)
        self.a.verwerk(bluez())
        self.assertTrue(draai(lambda: self.a.kanaal))
        self.a.ontvang(h('0400040006000202'))                   # in het doosje: wachten
        draai(lambda: False, .4)
        self.assertEqual(bus.log, [])
        self.a.ontvang(h('0400040006000000'))
        self.assertTrue(draai(lambda: len(bus.log) == 2, 1))
        self.assertEqual(bus.log, ['Disconnect', 'Connect'])
        self.assertTrue(draai(lambda: not self.a.herstelt, 1))

    def test_herstel_mislukt(self):
        bus = self.tijden(controle=.1)
        bus.fouten += ['br-connection-page-timeout'] * 3
        self.a.verwerk(bluez())
        self.assertTrue(draai(lambda: len(bus.log) == 4, 1))
        self.assertTrue(draai(lambda: not self.a.herstelt and not self.a.bezig, 1))
        self.assertFalse(self.a.verbonden)

    def test_geen_herstel_nodig(self):
        bus = self.tijden(controle=.2)
        self.a.verwerk(self.met_geluid())
        self.a.verwerk(bluez())                                 # geluid was er, ander apparaat nam het over
        draai(lambda: False, .4)
        self.a.verwerk(bluez(verbonden=False))
        self.a.verwerk(bluez())
        self.a.ontvang(h('040004000e0066554433221102'))         # ander apparaat speelt al
        draai(lambda: False, .4)
        self.a.verwerk(bluez(verbonden=False))
        self.a.verwerk(self.dubbel())
        self.a.verwerk(self.met_geluid())                       # heel even twee, bij het wisselen van codec
        draai(lambda: False, .4)
        self.a.verwerk(bluez(verbonden=False))
        self.a.verwerk(bluez())
        self.a.verwerk(bluez(verbonden=False))                  # meteen weer weg
        draai(lambda: False, .4)
        self.assertEqual(bus.log, [])

    def test_verbinden_probeert_opnieuw(self):
        bus = self.tijden()
        self.a.verwerk(bluez(verbonden=False))
        bus.fouten += ['br-connection-page-timeout']
        self.a.verbind()
        self.assertTrue(draai(lambda: not self.a.bezig, 1))
        self.assertEqual((bus.log, self.a.fout), (['Connect', 'Connect'], None))

    def test_speakers_nemen_niet_over(self):
        for standen, verwacht in ((['active'], ['stil']), (['active', 'idle'], ['stil']), ([], [])):
            self.verbind()
            for t in standen:
                self.transport(t)
            for pad in ('/hci0/muis', '/hci0/pods'):
                self.signaal('PropertiesChanged', pad, '(sa{sv}as)', ap.APPARAAT,
                             {'Connected': GLib.Variant('b', False)}, [])
            self.a.verwerk(bluez(verbonden=False))
            self.assertEqual(self.log(), verwacht)

    def test_macbook_neemt_over(self):
        self.verbind()
        self.transport('active')
        self.assertTrue(self.a.hier)
        self.transport_weg('/hci0/muis/fd1')
        self.assertEqual(self.log(), [])
        self.transport_weg()                # AirPods blijven zelf verbonden
        self.assertEqual(self.log(), ['stil'])
        self.assertFalse(self.a.hier)
        self.assertTrue(self.a.verbonden)
        self.transport('active')            # wij nemen het terug, daarna meldt het ander apparaat zich
        self.a.ontvang(h('040004000e0066554433221102'))
        self.assertEqual(self.log(), ['stil'])
        self.transport_weg()                # niet nog eens
        self.assertEqual(self.log(), [])

    def test_overname_kanaal_valt_eerst_weg(self):
        # zo ging het echt met een MacBook: eerst het besturingskanaal dicht, dan pas het geluidskanaal
        self.verbind()
        self.transport('active')
        self.anders.close()
        self.assertTrue(draai(lambda: not self.a.kanaal))
        self.assertTrue(self.a.hier)
        self.transport_weg()
        self.assertEqual(self.log(), ['stil'])

    def test_lang_stil_dan_weg(self):
        self.verbind()
        self.transport('active')
        self.transport('idle')
        self.a.speelt_tot -= 4              # vier seconden later
        self.transport_weg()
        self.assertEqual(self.log(), [])

    def test_speelde_al_bij_start(self):
        o = bluez()
        o['/hci0/pods/fd4'] = {ap.TRANSPORT: {'State': 'active'}}
        self.a.verwerk(o)
        self.transport_weg()
        self.assertEqual(self.log(), ['stil'])

    def test_kanaal_valt_weg(self):
        self.verbind()
        self.anders.close()
        self.assertTrue(draai(lambda: self.opens == 2 and self.a.kanaal))

    def test_opnieuw_na_weigering(self):
        self.fouten = [errno.ECONNREFUSED]
        self.verbind()
        self.assertEqual(self.opens, 2)

    def test_sleutel_kwijt(self):
        self.fouten = [errno.EBADE] * 9
        self.a.verwerk(bluez())
        self.assertTrue(draai(lambda: self.a.fout == 'sleutel'))

    def test_verbroken(self):
        self.verbind()
        self.a.ontvang(h(ACCU))
        self.a.verwerk(bluez(verbonden=False))
        self.assertIsNone(self.a.kanaal)
        self.assertEqual(self.a.accu, {})

    def test_alleen_airpods(self):
        self.a.verwerk(bluez(modalias='bluetooth:v004Cp0269d0100'))
        self.assertIsNone(self.a.pad)
        self.a.verwerk(bluez(gekoppeld=False))
        self.assertIsNone(self.a.pad)
        self.a.verwerk({})
        self.assertFalse(self.a.bluetooth)


class Geluidsmeter(unittest.TestCase):
    @staticmethod
    def toon(hz, sterkte=1.):
        import numpy as np
        x = sterkte * np.sin(2 * np.pi * hz * np.arange(mt.BLOK) / mt.TEMPO)
        return np.stack([x, x * .1], 1)

    def db(self, hz, sterkte=1.):
        return 10 * math.log10(mt.vermogen(self.toon(hz, sterkte)))

    def test_a_weging(self):
        # waarden uit de norm; een volle sinus heeft een vermogen van -3 dB
        for hz, wil in ((100, -19.1), (1000, 0), (2500, 1.3), (10000, -2.5)):
            self.assertAlmostEqual(self.db(hz) + 3.01, wil, delta=.3)
        self.assertAlmostEqual(self.db(1000, .1) - self.db(1000), -20, delta=.05)

    def test_niveau(self):
        self.assertAlmostEqual(mt.niveau(.1, 0), 100, delta=.01)        # EN 50332: vol volume, -10 dB signaal
        self.assertAlmostEqual(mt.niveau(.1, -24), 76, delta=.01)
        for p, v in ((0, 0), (.1, float('-inf')), (1e-10, 0)):          # 10 dB: onder het bereik
            self.assertIsNone(mt.niveau(p, v))
        self.assertEqual([mt.zone(d) for d in (79, 80, 89, 90)], ['goed', 'hard', 'hard', 'te hard'])

    def test_begrenzer(self):
        def speel(db, n, volume=0., b=None):
            b = b or mt.Begrenzer()
            p = 10 ** ((db - mt.VOL) / 10)
            return [r for r in (b.nieuw(p, volume) for _ in range(n)) if r]
        self.assertEqual(speel(79.5, 100), [])
        self.assertEqual(speel(85, 29), [])                             # nog geen drie seconden
        self.assertAlmostEqual(speel(85, 30)[0], 6, delta=.01)          # naar 79
        self.assertAlmostEqual(speel(100, 5)[0], 21, delta=.01)         # te hard: na een halve seconde
        self.assertEqual(speel(100, 100, -21), [])                      # daarna is het goed
        self.assertEqual(speel(100, 100, float('-inf')), [])            # gedempt
        b = mt.Begrenzer()
        self.assertEqual(speel(60, 25, b=b) + speel(88, 2, b=b) + speel(60, 25, b=b), [])   # één klap

    def test_uitvoer(self):
        s = {'name': 'bluez_output.00_11_22_33_44_55.1', 'mute': False, 'properties': {},
             'volume': {'l': {'db': '-23.88 dB'}, 'r': {'db': '-30,00 dB'}}}
        self.assertEqual(mt.uitvoer([{'name': 'speakers'}, s], MAC), (s['name'], -23.88))
        self.assertEqual(mt.uitvoer([dict(s, mute=True)], MAC)[1], float('-inf'))
        self.assertEqual(mt.uitvoer([dict(s, volume={'l': {'db': '-inf dB'}})], MAC)[1], float('-inf'))
        self.assertEqual(mt.uitvoer([dict(s, properties={'monitor.channel-volumes': 'true'})], MAC)[1], 0)
        self.assertIsNone(mt.uitvoer([{'name': 'speakers'}], MAC))


class Overig(unittest.TestCase):
    def test_profiel(self):
        kaart = {'profiles': {'off': {'priority': 0}, 'a2dp-sink-sbc': {'priority': 18},
                              'a2dp-sink': {'priority': 20}, 'headset-head-unit': {'priority': 7},
                              'headset-head-unit-cvsd': {'priority': 9, 'available': False}}}
        self.assertEqual(ap.kies_profiel(kaart, False), 'a2dp-sink')
        self.assertEqual(ap.kies_profiel(kaart, True), 'headset-head-unit')
        self.assertIsNone(ap.kies_profiel({'profiles': {}}, True))

    def test_welke_speler(self):
        s = ap.Spelers()
        self.assertEqual(s.kies({'a': 'Paused', 'b': 'Playing'}), 'b')
        self.assertEqual(s.kies({'a': 'Stopped', 'b': 'Paused'}), 'b')
        self.assertIsNone(s.kies({}))
        s.laatste = 'a'
        self.assertEqual(s.kies({'b': 'Paused', 'a': 'Paused'}), 'a')
        self.assertEqual(s.kies({'b': 'Playing', 'a': 'Paused'}), 'b')

    def test_alles_vertaald(self):
        bron = os.path.join(os.path.dirname(os.path.abspath(taal.__file__)), 'venster.py')
        with open(bron) as f:
            boom = ast.parse(f.read())
        n = 0
        for k in ast.walk(boom):
            if isinstance(k, ast.Call) and getattr(k.func, 'id', getattr(k.func, 'attr', '')) in ('T', 'kop', 'vink'):
                for arg in k.args[-1:]:
                    if isinstance(arg, ast.Constant):
                        n += 1
                        self.assertIn(arg.value, taal.EN)
        self.assertGreater(n, 25)


if __name__ == '__main__':
    unittest.main()
