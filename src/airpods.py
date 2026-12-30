# SPDX-License-Identifier: GPL-3.0-or-later
"""Achterkant: Bluetooth (BlueZ), het besturingskanaal van de AirPods, muziekspelers en geluid."""
import errno, json, os, socket, subprocess, threading, time
from gi.repository import Gio, GLib, GObject
import protocol as p

BESTAND = os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'),
                       'airpods-linux', 'instellingen.json')
STANDAARD = {'oorstop': True, 'accumelding': True, 'paneel': True, 'kaart': True, 'steel': True, 'bescherming': False,
             'houdstanden': 0}      # 0: nooit gekozen, dan laten we de AirPods met rust
APPARAAT = 'org.bluez.Device1'
TRANSPORT = 'org.bluez.MediaTransport1'      # het geluidskanaal; bestaat alleen als wij geluid kunnen sturen
MPRIS, SPELER = 'org.mpris.MediaPlayer2.', 'org.mpris.MediaPlayer2.Player'
WACHT = (1, 2, 4, 8, 15, 30)            # seconden tussen pogingen voor het besturingskanaal
# Linux verbindt het geluid zelf; ons kanaal wacht daarop, zodat ze elkaar niet in de weg zitten (seconden)
NA_GELUID, ZONDER_GELUID, CONTROLE = 1, 5, 8
# herstellen: rust na het loskoppelen, tussen pogingen, voor het hervatten, en hoe vaak het hooguit mag (seconden)
RUST, TUSSEN, NA_HERSTEL, NIET_VAKER = 5, 2, 4, 120


LOGBOEK = os.path.join(os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache'), 'airpods-linux', 'logboek')

DOOSJES = os.path.join(os.path.dirname(BESTAND), 'doosjes.json')


def log(tekst):
    """Klein logboek van overnames, pauzes en steeldrukken; blijft onder de 100 kB."""
    try:
        os.makedirs(os.path.dirname(LOGBOEK), exist_ok=True)
        vol = os.path.exists(LOGBOEK) and os.path.getsize(LOGBOEK) > 100000
        with open(LOGBOEK, 'w' if vol else 'a') as f:
            f.write('%s %s\n' % (time.strftime('%d-%m %H:%M:%S'), tekst))
    except OSError:
        pass


def lees_doosjes():
    """Laatst bekende accu per doosje: {mac: (lading, tijdstip, laadde)}."""
    try:
        with open(DOOSJES) as f:
            # versie 1.4.0 bewaarde nog niet of het doosje laadde
            return {m: (int(d[0]), float(d[1]), len(d) > 2 and bool(d[2]))
                    for m, d in json.load(f).items() if 0 <= d[0] <= 100}
    except (OSError, ValueError, TypeError, AttributeError, KeyError, IndexError):
        return {}


def bewaar_doosjes(d):
    try:
        os.makedirs(os.path.dirname(DOOSJES), exist_ok=True)
        with open(DOOSJES + '.nieuw', 'w') as f:
            json.dump(d, f)
        os.replace(DOOSJES + '.nieuw', DOOSJES)
    except OSError:
        pass


def lees_instellingen():
    s = dict(STANDAARD)
    try:
        with open(BESTAND) as f:
            s.update({k: v for k, v in json.load(f).items() if k in s and type(v) is type(s[k])})
    except (OSError, ValueError, AttributeError):
        pass
    return s


def bewaar_instellingen(s):
    os.makedirs(os.path.dirname(BESTAND), exist_ok=True)
    with open(BESTAND + '.nieuw', 'w') as f:
        json.dump(s, f, indent=2)
    os.replace(BESTAND + '.nieuw', BESTAND)


def open_kanaal(mac):
    s = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_SEQPACKET, socket.BTPROTO_L2CAP)
    try:
        s.settimeout(8)
        s.connect((mac, p.PSM))
        return s
    except OSError:
        s.close()
        raise


def in_draad(werk, klaar):
    """Doet werk() buiten het venster om en geeft het resultaat daarna aan klaar()."""
    def draai():
        r = werk()
        GLib.idle_add(lambda: klaar(r) and False)
    threading.Thread(target=draai, daemon=True).start()


# ---------------------------------------------------------------- geluid (PipeWire of PulseAudio)
def pactl(*a):
    try:
        r = subprocess.run(('pactl',) + a, capture_output=True, text=True, timeout=5,
                           env=dict(os.environ, LC_ALL='C.UTF-8'))
        return r.stdout if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def kies_profiel(kaart, bellen):
    """Beste beschikbare profiel voor muziek of voor bellen."""
    begin = ('headset', 'handsfree') if bellen else ('a2dp',)
    keus = [(v.get('priority', 0), k) for k, v in kaart.get('profiles', {}).items()
            if k.startswith(begin) and v.get('available', True)]
    return max(keus)[1] if keus else None


def geluidskaart(mac):
    try:
        kaarten = json.loads(pactl('-f', 'json', 'list', 'cards') or '[]')
    except ValueError:
        return None
    return next((k for k in kaarten if k.get('name') == 'bluez_card.' + mac.replace(':', '_')), None)


def geluid_stand(mac):
    """(actief, mogelijk): 'muziek', 'bellen' of None, en welke van de twee er te kiezen zijn."""
    k = geluidskaart(mac) or {}
    actief = k.get('active_profile', '')
    return ('muziek' if actief.startswith('a2dp') else 'bellen' if actief.startswith(('headset', 'handsfree')) else None,
            tuple(n for n, bellen in (('muziek', False), ('bellen', True)) if kies_profiel(k, bellen)))


def zet_geluid(mac, bellen):
    k = geluidskaart(mac)
    profiel = k and kies_profiel(k, bellen)
    return bool(profiel) and pactl('set-card-profile', k['name'], profiel) is not None


def is_uitvoer(mac):
    return mac.replace(':', '_') in (pactl('get-default-sink') or '').replace(':', '_')


# ---------------------------------------------------------------- muziekspelers
class Spelers:
    """Pauzeert wat er speelt en laat later precies die spelers weer verdergaan."""
    STEEL = {p.EENMAAL: 'PlayPause', p.TWEEMAAL: 'Next', p.DRIEMAAL: 'Previous'}

    def __init__(self):
        self.gestopt = []
        self.laatste = None             # speler die het laatst speelde; die hervat bij een druk op de steel

    def _roep(self, bus, naam, pad, vlak, wat, arg=None):
        return bus.call_sync(naam, pad, vlak, wat, arg, None, Gio.DBusCallFlags.NO_AUTO_START, 1000, None).unpack()

    def _standen(self, bus):
        """{naam: 'Playing', 'Paused' of 'Stopped'} van alle spelers."""
        uit = {}
        for n in self._roep(bus, 'org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus',
                            'ListNames')[0]:
            if n.startswith(MPRIS) and not n.endswith('.playerctld'):
                try:
                    uit[n] = self._roep(bus, n, '/org/mpris/MediaPlayer2', 'org.freedesktop.DBus.Properties', 'Get',
                                        GLib.Variant('(ss)', (SPELER, 'PlaybackStatus')))[0]
                except GLib.Error as e:
                    log('speler %s antwoordt niet: %s' % (n[len(MPRIS):], e.message))
        return uit

    def kies(self, standen):
        """Welke speler de steel bedient: wat speelt, anders wat het laatst speelde, anders wat gepauzeerd is."""
        speelt = [n for n, s in standen.items() if s == 'Playing']
        if self.laatste in speelt or (not speelt and self.laatste in standen):
            return self.laatste
        return next(iter(speelt or [n for n, s in standen.items() if s == 'Paused']), None)

    def steel(self, druk):
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION)
            naam = self.kies(self._standen(bus))
            if naam and druk in self.STEEL:
                self.laatste = naam
                self._roep(bus, naam, '/org/mpris/MediaPlayer2', SPELER, self.STEEL[druk])
        except GLib.Error:
            pass

    def pauze(self, onthoud=True):
        """Pauzeert alles wat speelt; met onthoud=False gaat het straks niet vanzelf verder."""
        if not onthoud:
            self.gestopt = []
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION)
            standen = self._standen(bus)
        except GLib.Error as e:
            log('pauze mislukt: %s' % e.message)
            return
        log('pauze: %s' % (', '.join('%s %s' % (n[len(MPRIS):], s) for n, s in standen.items()) or 'geen spelers'))
        for n in [n for n, s in standen.items() if s == 'Playing']:
            try:
                self._roep(bus, n, '/org/mpris/MediaPlayer2', SPELER, 'Pause')
                if onthoud and n not in self.gestopt:
                    self.gestopt.append(n)
                self.laatste = n
            except GLib.Error as e:
                log('pauze %s mislukt: %s' % (n[len(MPRIS):], e.message))

    def verder(self):
        namen, self.gestopt = self.gestopt, []
        for n in namen:
            try:
                self._roep(Gio.bus_get_sync(Gio.BusType.SESSION), n, '/org/mpris/MediaPlayer2', SPELER, 'Play')
            except GLib.Error:
                pass


# ---------------------------------------------------------------- de AirPods
def doosje_laadt(oud, lading, gemeld, nu, gestegen):
    """(laadt, tijdstip van de laatste stijging) van het doosje.

    De eerste AirPods Pro melden soms 'laadt niet op' terwijl het doosje aan de lader ligt. Stijgt het percentage,
    dan krijgt het stroom. Daalt het, of stijgt het tien minuten niet, dan gaan we daar niet meer van uit."""
    if oud and lading > oud[0] and nu - oud[1] < 1800:      # langer geleden zegt niets over nu
        gestegen = nu
    elif oud and lading < oud[0]:
        gestegen = 0
    return gemeld or nu - gestegen < 600, gestegen


class AirPods(GObject.Object):
    """Toestand van de AirPods. 'veranderd' gaat af bij elke wijziging, 'accu-laag' bij 20 en 10 procent."""
    __gsignals__ = {'veranderd': (GObject.SignalFlags.RUN_FIRST, None, ()),
                    'accu-laag': (GObject.SignalFlags.RUN_FIRST, None, (int,))}

    def __init__(self, instellingen, bus=None, opener=open_kanaal, spelers=None, uitvoer=is_uitvoer):
        super().__init__()
        self.s = instellingen
        self.opener, self.uitvoer = opener, uitvoer
        self.spelers = spelers or Spelers()
        self.bus = bus
        self.pad = self.mac = self.naam = self.model = self.eigen_mac = None
        self.verbonden = self.vertrouwd = self.gekoppeld = False
        self.bluetooth = False
        self.bezig = False
        self.fout = None                # 'sleutel', 'verbinden' of None
        self.kanaal = None
        self.poging = 0
        self.klok = None
        self.ronde = 0                  # verhoogt bij elke (ver)breking; oude pogingen vervallen dan
        self.wacht_vernieuw = None
        self.doosjes = lees_doosjes()
        self.accubericht = None
        self.gestegen = {}              # wanneer de accu van een doosje het laatst steeg
        self.verbinding = 0             # telt verbindingen, voor de controle op ontbrekend geluid
        self.geluid_gezien = False      # had deze verbinding een geluidskanaal?
        self.kanalen = 0                # aantal muziekkanalen; hoort er één te zijn
        self.herstelt = False           # bezig met zelf opnieuw verbinden
        self.hersteld = float('-inf')   # wanneer dat het laatst gebeurde
        self.wacht_geluid = False       # besturingskanaal wacht nog op het geluid
        self.viel_weg = False           # verbinding was weg; kan binnen een kwart seconde alweer terug zijn
        self.speelt_tot = 0             # tot wanneer er geluid van deze computer naar de AirPods ging
        self.leeg()

    def leeg(self):
        self.accu, self.oren, self.waarden = {}, None, {}
        self.volgorde = ()              # welk oortje het eerste en tweede is in de berichten
        self.oorstop = p.Oorstop()
        self.hier = None                # True: deze computer gebruikte ze het laatst, False: een ander apparaat
        self.gesprek = False
        self.steeldoor = None           # laatst gestuurde waarde van STEELDOOR
        self.gemeld = 100
        self.firmware = None

    @property
    def standen(self):
        return p.MODELLEN[self.model][1] if self.model else ()

    # ------------------------------------------------ BlueZ
    def start(self):
        try:
            self.bus = self.bus or Gio.bus_get_sync(Gio.BusType.SYSTEM)
        except GLib.Error:
            return
        for vlak, wat in (('org.freedesktop.DBus.Properties', 'PropertiesChanged'),
                          ('org.freedesktop.DBus.ObjectManager', 'InterfacesAdded'),
                          ('org.freedesktop.DBus.ObjectManager', 'InterfacesRemoved')):
            self.bus.signal_subscribe('org.bluez', vlak, wat, None, None, Gio.DBusSignalFlags.NONE, self._signaal)
        self.vernieuw()

    def _signaal(self, _, __, pad, ___, wat, inhoud):
        # meteen reageren: als de AirPods wegvallen, schuift het geluid direct door naar de speakers
        i = inhoud.unpack()
        if wat == 'PropertiesChanged':
            if pad == self.pad and i[1].get('Connected') is False:
                self.stil_bij_weg('verbinding weg')
                self.viel_weg, self.hier = True, None
            elif self.pad and pad.startswith(self.pad + '/') and i[0] == TRANSPORT and 'State' in i[1]:
                self._geluid(i[1]['State'] == 'active')
        elif wat == 'InterfacesRemoved' and self.pad and i[0].startswith(self.pad + '/') and TRANSPORT in i[1]:
            # een ander apparaat neemt het over: de AirPods blijven verbonden, alleen het geluid gaat weg
            self.stil_bij_weg('geluidskanaal weg')
            self.hier = None if self.viel_weg else False
            self.steel_bij()
            self.emit('veranderd')
        if not self.wacht_vernieuw:     # zoeken geeft stromen signalen; bundel ze
            self.wacht_vernieuw = GLib.timeout_add(250, self._vernieuw_nu)

    def _vernieuw_nu(self):
        self.wacht_vernieuw = None
        self.vernieuw()
        return False

    def vernieuw(self):
        def klaar(bus, r):
            try:
                self.verwerk(bus.call_finish(r).unpack()[0])
            except GLib.Error:
                self.verwerk({})
        self.bus.call('org.bluez', '/', 'org.freedesktop.DBus.ObjectManager', 'GetManagedObjects',
                      None, None, Gio.DBusCallFlags.NONE, 5000, None, klaar)

    def verwerk(self, objecten):
        """Kiest de AirPods uit alles wat BlueZ kent: liefst verbonden, anders gekoppeld."""
        self.bluetooth = any(o.get('org.bluez.Adapter1', {}).get('Powered') for o in objecten.values())
        keus = [(bool(o[APPARAAT].get('Connected')), bool(o[APPARAAT].get('Paired')), pad)
                for pad, o in objecten.items() if APPARAAT in o and p.model(o[APPARAAT].get('Modalias'))]
        keus = [k for k in keus if k[1]]
        pad = max(keus)[2] if keus else None
        if pad != self.pad:
            self.sluit()
            self.fout = None
        d = objecten[pad][APPARAAT] if pad else {}
        self.pad, self.mac = pad, d.get('Address')
        adapter = objecten.get(pad.rsplit('/', 1)[0], {}) if pad else {}
        self.eigen_mac = (adapter.get('org.bluez.Adapter1', {}).get('Address') or '').upper()
        self.naam, self.model = d.get('Alias'), p.model(d.get('Modalias'))
        self.gekoppeld, self.vertrouwd = bool(d.get('Paired')), bool(d.get('Trusted'))
        verbonden = bool(d.get('Connected'))
        eerder, self.kanalen = self.kanalen, sum(TRANSPORT in o for q, o in objecten.items()
                                                 if verbonden and q.startswith(pad + '/'))
        geluid = self.kanalen > 0
        nieuw = verbonden and (self.viel_weg or not self.verbonden)
        self.viel_weg = False
        if nieuw:
            log('verbonden, geluid: %s' % ('ja' if geluid else 'nog niet'))
            self.verbinding += 1
            self.geluid_gezien = False
        if nieuw or self.kanalen > 1 >= eerder:
            GLib.timeout_add(int(CONTROLE * 1000), self._controleer, self.verbinding)
        self.geluid_gezien = self.geluid_gezien or geluid
        if verbonden and not self.verbonden:
            self.verbonden = True
            if any(o.get(TRANSPORT, {}).get('State') == 'active' for q, o in objecten.items() if q.startswith(pad + '/')):
                self._geluid(True)      # er speelde al iets toen dit programma startte
            self.wacht_geluid = not geluid
            self._plan(NA_GELUID if geluid else ZONDER_GELUID)
        elif geluid and self.wacht_geluid:
            self.wacht_geluid = False
            if not self.kanaal and self.klok:
                self._plan(NA_GELUID)
        elif not verbonden and (self.verbonden or self.kanaal):
            self.stil_bij_weg('verbinding weg')
            self.sluit()
        self.emit('veranderd')

    def _controleer(self, verbinding):
        """Na het verbinden: klopt het muziekkanaal? Zo niet, dan één keer netjes opnieuw verbinden.

        Linux en de AirPods beginnen soms tegelijk. Dan zijn er twee muziekkanalen en komt er geen geluid uit, of er is
        er geen en blijft alleen bellen over. Viel het kanaal later weg of speelt een ander apparaat, dan niets doen."""
        if verbinding != self.verbinding or not self.verbonden or self.hier is False or self.herstelt:
            return False
        if self.kanalen < 2 and self.geluid_gezien:
            return False
        if self.bezig or (self.oren and p.IN_OOR not in self.oren):
            return True                 # in het doosje of uit het oor zijn ze slecht bereikbaar: straks nog eens
        if time.monotonic() - self.hersteld < NIET_VAKER:
            log('muziekkanaal klopt nog niet (%d), niet nog eens herstellen' % self.kanalen)
            return False
        log('muziekkanaal klopt niet (%d), opnieuw verbinden' % self.kanalen)
        self.hersteld = time.monotonic()
        self.herstelt = self.bezig = True
        self.fout = None
        self.emit('veranderd')
        mac = self.mac
        # eerst pauzeren, anders gaat de muziek intussen verder over de speakers
        in_draad(lambda: self.s['oorstop'] and self.uitvoer(mac) and self.spelers.pauze(), lambda _: self._herstel(mac))
        return False

    def _herstel(self, mac):
        def los(_):
            GLib.timeout_add(int(RUST * 1000), lambda: self._roep_verbinden(klaar) and False)

        def klaar(fout):
            self.bezig = False
            log('herstel: %s' % (fout or 'verbonden'))
            GLib.timeout_add(int(NA_HERSTEL * 1000), einde)
            self.vernieuw()

        def einde():
            self.herstelt = False
            # alleen verder als het geluid weer naar de AirPods gaat
            in_draad(lambda: self.uitvoer(mac) and self.spelers.verder(), lambda _: None)
            return False
        self._apparaat('Disconnect', los)

    def _apparaat(self, wat, klaar):
        """Roept Connect of Disconnect van BlueZ aan; klaar() krijgt de foutmelding, of None als het lukte."""
        def antwoord(bus, r):
            try:
                bus.call_finish(r)
                fout = None
            except GLib.Error as e:
                fout = e.message
            klaar(fout)
        self.bus.call('org.bluez', self.pad, APPARAAT, wat, None, None, Gio.DBusCallFlags.NONE, 30000, None, antwoord)

    def _roep_verbinden(self, klaar, over=2):
        """Verbinden; antwoorden de AirPods niet op tijd, dan nog hooguit twee keer."""
        if self.verbonden or not self.pad:      # ze waren ons voor, of ze zijn intussen ontkoppeld
            klaar(None if self.verbonden else 'niet meer gekoppeld')
            return

        def antwoord(fout):
            if fout and 'page-timeout' in fout and over:
                GLib.timeout_add(int(TUSSEN * 1000), lambda: self._roep_verbinden(klaar, over - 1) and False)
            else:
                klaar(fout)
        self._apparaat('Connect', antwoord)

    def _geluid(self, aan):
        """Er gaat wel of geen geluid van deze computer naar de AirPods."""
        if aan:
            self.speelt_tot = float('inf')
            self.hier = True
            self.steel_bij()
            self.emit('veranderd')
        else:       # vlak voor het verbreken stopt het geluid soms al; tel de laatste seconden mee
            self.speelt_tot = min(self.speelt_tot, time.monotonic() + 3)

    def stil_bij_weg(self, reden):
        """AirPods vallen weg: pauzeer wat erop speelde, zodat de speakers het niet overnemen."""
        speelde = time.monotonic() < self.speelt_tot
        log('weg: %s, speelde hier: %s' % (reden, speelde))
        if self.herstelt:               # al gepauzeerd, en straks gaat het vanzelf verder
            speelde = False
        if self.s['oorstop'] and speelde:
            in_draad(lambda: self.spelers.pauze(onthoud=False), lambda _: None)
        self.speelt_tot = 0

    def verbind(self, aan=True):
        if not self.pad or self.bezig:
            return
        if not aan:
            self.stil_bij_weg('losgekoppeld')
        self.bezig, self.fout = True, None
        self.emit('veranderd')

        def klaar(fout):
            self.bezig = False
            if fout and aan and self.fout is None:
                self.fout = 'verbinden'
                # BlueZ zegt niet waarom; het kanaal zelf wel (EBADE: koppelsleutel geweigerd, soms tijdelijk)
                in_draad(lambda m=self.mac: self._sleutel_kwijt(m), self._sleutel_uitslag)
            self.vernieuw()
        if aan:
            self._roep_verbinden(klaar)
        else:
            self._apparaat('Disconnect', klaar)

    def _sleutel_kwijt(self, mac):
        try:
            self.opener(mac).close()
        except OSError as e:
            return e.errno == errno.EBADE
        return False

    def _sleutel_uitslag(self, kwijt):
        if kwijt and not self.kanaal:
            self.fout = 'sleutel'
            self.emit('veranderd')

    def vertrouw(self, aan):
        """Vertrouwde AirPods mogen zelf verbinden als je het doosje opent."""
        if self.pad:
            self.bus.call('org.bluez', self.pad, 'org.freedesktop.DBus.Properties', 'Set',
                          GLib.Variant('(ssv)', (APPARAAT, 'Trusted', GLib.Variant('b', aan))),
                          None, Gio.DBusCallFlags.NONE, 5000, None, None)

    # ------------------------------------------------ besturingskanaal
    def _plan(self, seconden):
        if self.klok:
            GLib.source_remove(self.klok)
        self.klok = GLib.timeout_add(int(seconden * 1000) + 50, self._open)

    def _open(self):
        self.klok = None
        self.wacht_geluid = False
        if self.kanaal or not self.verbonden:
            return False
        ronde, mac = self.ronde, self.mac

        def werk():
            try:
                return self.opener(mac), None
            except OSError as e:
                return None, e.errno

        def klaar(r):
            kanaal, fout = r
            if ronde != self.ronde or self.kanaal:      # intussen verbroken
                if kanaal:
                    kanaal.close()
                return
            if kanaal:
                self.koppel_kanaal(kanaal)
                return
            if fout == errno.EBADE:
                self.fout = 'sleutel'
                self.emit('veranderd')
            if self.poging < len(WACHT):
                self._plan(WACHT[self.poging])
                self.poging += 1
        in_draad(werk, klaar)
        return False

    def koppel_kanaal(self, kanaal):
        kanaal.setblocking(False)
        self.kanaal, self.fout = kanaal, None
        self.bron = GLib.io_add_watch(kanaal.fileno(), GLib.PRIORITY_DEFAULT,
                                      GLib.IOCondition.IN | GLib.IOCondition.HUP | GLib.IOCondition.ERR, self._lees)
        self._stuur(p.HANDDRUK)
        if p.ADAPTIEF in self.standen:
            GLib.timeout_add(200, lambda: self._stuur(p.EXTRA) and False)
        GLib.timeout_add(400, lambda: self._stuur(p.MELDINGEN) and False)
        GLib.timeout_add(700, lambda: self.steel_bij() and False)
        if self.s['houdstanden']:       # een ander apparaat kan dit intussen veranderd hebben
            GLib.timeout_add(900, lambda: self.zet(p.HOUDSTANDEN, self.s['houdstanden']) and False)
        self.emit('veranderd')

    def _stuur(self, d):
        if not self.kanaal:
            return False
        try:
            self.kanaal.send(d)
            return True
        except OSError:
            self._kanaal_weg()
            return False

    def _lees(self, _, wat):
        try:
            d = self.kanaal.recv(4096)
        except BlockingIOError:
            if not wat & (GLib.IOCondition.HUP | GLib.IOCondition.ERR):
                return True
            d = b''
        except OSError:
            d = b''
        if not d:
            self.bron = None
            self._kanaal_weg()
            return False
        self.ontvang(d)
        return True

    def _kanaal_weg(self):
        """Kanaal dicht terwijl Bluetooth misschien nog verbonden is: opnieuw proberen."""
        log('besturingskanaal weg')
        nog, hier = self.verbonden, self.hier
        self.sluit()
        # bij een overname valt dit kanaal als eerste weg; onthoud wie er speelde
        self.verbonden, self.hier = nog, hier
        if nog:
            self.poging = 1
            self._plan(WACHT[0])
        self.emit('veranderd')

    def sluit(self):
        self.ronde += 1
        if self.klok:
            GLib.source_remove(self.klok)
            self.klok = None
        if self.kanaal:
            if self.steeldoor:          # anders doet de steel het straks ook op de iPhone niet
                try:
                    self.kanaal.send(p.opdracht(p.STEELDOOR, 0))
                except OSError:
                    pass
            if self.bron:
                GLib.source_remove(self.bron)
            self.kanaal.close()
        self.kanaal = self.bron = None
        self.verbonden = False
        self.poging = 0
        self.leeg()

    def ontvang(self, d):
        r = p.lees(d)
        if not r:
            return
        soort, inhoud = r
        if soort == 'accu':
            if d != self.accubericht:       # ruwe bytes, om onbekende laadstanden te herkennen
                self.accubericht = d
                log('accu: %s' % d[7:].hex(' '))
            self.volgorde = tuple(k for k in inhoud if k != 'doosje') or self.volgorde
            self.accu.update(inhoud)
            if inhoud.get('doosje') and self.mac:
                # het doosje meldt zich alleen via een oortje dat erin zit; onthoud de stand voor daarna
                (lading, laadt), oud, nu = inhoud['doosje'], self.doosjes.get(self.mac), time.time()
                laadt, self.gestegen[self.mac] = doosje_laadt(oud, lading, laadt, nu, self.gestegen.get(self.mac, 0))
                self.accu['doosje'] = (lading, laadt)
                self.doosjes[self.mac] = (lading, nu, laadt)
                if not oud or (oud[0], oud[2]) != (lading, laadt) or nu - oud[1] > 60:
                    bewaar_doosjes(self.doosjes)
            self._accu_laag()
        elif soort == 'oren':
            self.oren = inhoud
            wat = self.oorstop.nieuw(inhoud)
            if self.s['oorstop'] and wat == 'pauze':
                mac = self.mac
                # alleen pauzeren als het geluid ook echt naar de AirPods gaat
                in_draad(lambda: self.uitvoer(mac) and self.spelers.pauze(), lambda _: None)
            elif wat == 'verder':
                in_draad(self.spelers.verder, lambda _: None)
        elif soort == 'bron':
            mac, wat = inhoud
            self.gesprek = wat == p.GESPREK
            log('AirPods melden: %s, soort %d' % ('deze computer' if mac == self.eigen_mac else 'ander apparaat', wat))
            if wat != p.STIL and mac != self.eigen_mac:
                self.stil_bij_weg('ander apparaat speelt')
            elif wat != p.STIL:
                self.speelt_tot = float('inf')
            if wat != p.STIL:           # bij stilte telt wie ze het laatst gebruikte
                self.hier = mac == self.eigen_mac
            self.steel_bij()
        elif soort == 'steel':
            log('steel: druk %d, hier: %s' % (inhoud, self.hier))
            if self.steeldoor:
                in_draad(lambda: self.spelers.steel(inhoud), lambda _: None)
        elif soort == 'info':
            naam, versie = inhoud
            if versie != self.firmware:         # de naam zelf hoort niet in het logboek
                log('firmware: %s, naam %s' % (versie, 'gelijk' if naam == self.naam else 'anders dan in Linux'))
            self.firmware = versie
        else:
            if inhoud[0] == p.MICROFOON:
                log('microfoon: %d' % inhoud[1])
            self.waarden[inhoud[0]] = inhoud[1]
        self.emit('veranderd')

    def plek(self, deel):
        """Waar oortje 'links' of 'rechts' is (IN_OOR, UIT_OOR, IN_DOOSJE), of None."""
        if self.oren and len(self.volgorde) == 2 and deel in self.volgorde:
            return self.oren[self.volgorde.index(deel)]
        return None

    def doosje_eerder(self):
        """(lading, tijdstip, laadde) van het doosje van eerder, of None als de stand nu bekend is of nooit gemeld."""
        return None if self.accu.get('doosje') else self.doosjes.get(self.mac)

    def laagste(self):
        """Laagste lading van de oortjes met of hij laadt, of None."""
        standen = [self.accu[k] for k in ('links', 'rechts', 'heel') if self.accu.get(k)]
        return min(standen) if standen else None

    def _accu_laag(self):
        l = self.laagste()
        if not l:
            return
        if l[1] or l[0] > 25:
            self.gemeld = 100
        for grens in (10, 20):
            if l[0] <= grens and not l[1]:
                if self.gemeld > grens:
                    self.gemeld = grens
                    if self.s['accumelding']:
                        self.emit('accu-laag', l[0])
                break

    def steel_bij(self):
        """Vraagt de AirPods steeldrukken door te geven zolang deze computer ze gebruikt, en anders niet."""
        wil = 7 if self.s['steel'] and self.hier and not self.gesprek else 0
        if self.kanaal and wil != self.steeldoor and self._stuur(p.opdracht(p.STEELDOOR, wil)):
            self.steeldoor = wil

    def hernoem(self, naam):
        """Geeft de AirPods een andere naam, en Linux ook: dat vraagt de naam anders pas later opnieuw op."""
        naam = ' '.join(naam.split())
        if not naam or naam == self.naam or not self._stuur(p.hernoem(naam)):
            return
        log('naam gewijzigd')
        self.naam = naam
        if self.bus:
            self.bus.call('org.bluez', self.pad, 'org.freedesktop.DBus.Properties', 'Set',
                          GLib.Variant('(ssv)', (APPARAAT, 'Alias', GLib.Variant('s', naam))),
                          None, Gio.DBusCallFlags.NONE, 5000, None, None)
        self.emit('veranderd')

    def zet(self, wat, waarde):
        """Past een instelling in de AirPods aan. Ze bevestigen het zelf met hetzelfde bericht."""
        if self._stuur(p.opdracht(wat, waarde)):
            self.waarden[wat] = waarde
            self.emit('veranderd')
