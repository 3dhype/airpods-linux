#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""AirPods op Linux: paneelicoontje, kaartje en venster. Met --achtergrond start alleen het icoontje."""
import os, shutil, signal, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gi
gi.require_version('Gdk', '3.0')
gi.require_version('Gtk', '3.0')
gi.require_version('PangoCairo', '1.0')
from gi.repository import Gdk, Gio, GLib, Gtk, PangoCairo
import airpods as ap
import meter as mt
import protocol as p
import tekening as t
from taal import T
try:
    gi.require_version('XApp', '1.0')
    from gi.repository import XApp
except (ValueError, ImportError):
    XApp = None             # geen paneelicoontje, wel het venster

STANDNAAM = {p.UIT: 'Uit', p.TRANSPARANT: 'Transparant', p.ADAPTIEF: 'Adaptief', p.RUIS: 'Ruisonderdrukking'}
STANDBIT = {p.UIT: 1, p.RUIS: 2, p.TRANSPARANT: 4, p.ADAPTIEF: 8}
DEELNAAM = {'links': 'Links', 'rechts': 'Rechts', 'doosje': 'Doosje', 'heel': 'Koptelefoon'}
PLEK = {p.IN_OOR: 'in je oor', p.UIT_OOR: 'uit je oor', p.IN_DOOSJE: 'in het doosje'}
MAP = os.path.dirname(os.path.abspath(__file__))
PLAATJES = os.path.join(GLib.get_user_cache_dir(), 'airpods-linux')
HOOG = 192              # hoogte van de tekening met de beelden en accustanden
# Alleen maten; kleuren, knoppen en schakelaars komen van het thema van de gebruiker.
CSS = b"""
.airpods .naam { font-size: 15pt; font-weight: bold; }
.airpods .dbtekst { font-size: 12pt; font-weight: bold; }
.airpods .rij { padding: 8px 14px; min-height: 28px; }
.airpods.kaart { background: none; }
"""


def stijl(venster):
    """Zet de maten op een venster en geeft de kleuren van het thema terug, voor wat we zelf tekenen."""
    css = Gtk.CssProvider()
    css.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_screen(venster.get_screen(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    st = venster.get_style_context()
    st.add_class('airpods')

    def kleur(naam, anders):
        gevonden, k = st.lookup_color(naam)
        return (k.red, k.green, k.blue) if gevonden else anders
    tekst, grond = kleur('theme_fg_color', (.2, .2, .2)), kleur('theme_bg_color', (.95, .95, .95))
    return {'tekst': tekst, 'grond': grond, 'zacht': tuple(t_ * .65 + g * .35 for t_, g in zip(tekst, grond))}


def label(tekst, soort=None, **k):
    l = Gtk.Label(label=tekst, **k)
    if soort:
        l.get_style_context().add_class(soort)
    return l


def open_bluetooth(*_):
    for opdracht in (['blueman-manager'], ['cinnamon-settings', 'bluetooth'], ['gnome-control-center', 'bluetooth']):
        if shutil.which(opdracht[0]):
            subprocess.Popen(opdracht, start_new_session=True)
            return


def statustekst(a):
    if a.bezig:
        return T('Bezig…')
    if not a.bluetooth:
        return T('Bluetooth staat uit.')
    if not a.pad:
        return T('Geen gekoppelde AirPods gevonden. Koppel ze eerst bij Bluetooth-instellingen.')
    if a.fout == 'sleutel':
        return T('De AirPods weigeren de verbinding. Doe ze in je oren en probeer het nog eens. Blijft het zo? '
                 'Verwijder ze dan bij Bluetooth-instellingen en koppel ze opnieuw: open het doosje en houd het '
                 'knopje achterop ingedrukt tot het lampje wit knippert.')
    if a.verbonden:
        if not a.kanaal:
            return T('Verbonden, wachten op de AirPods…')
        return (T('Verbonden') if a.hier is None else T('Verbonden, in gebruik op deze computer') if a.hier
                else T('Verbonden, in gebruik op een ander apparaat'))
    if a.fout:
        return T('Verbinden lukte niet. Open het doosje of doe de oortjes in, en probeer het nog eens.')
    return T('Niet verbonden')


def wanneer(tijdstip):
    """'om 14:32', 'gisteren' of '24-12'."""
    toen, nu = time.localtime(tijdstip), time.localtime()
    if toen[:3] == nu[:3]:
        return T('om %s') % time.strftime('%H:%M', toen)
    if toen[:3] == time.localtime(time.mktime(nu[:3] + (12, 0, 0, 0, 0, -1)) - 86400)[:3]:
        return T('gisteren')
    return time.strftime('%d-%m', toen)


def teken_delen(w, cr, a, kleuren):
    """Oortjes en doosje met hun accu, en waar ze zijn."""
    delen = ('heel',) if 'heel' in a.accu else ('links', 'doosje', 'rechts')
    breed = w.get_allocated_width() / len(delen)
    tekst, zacht = kleuren['tekst'], kleuren['zacht']

    def schrijf(regel, y, soort, kleur, extra=0):
        lay = w.create_pango_layout('')
        lay.set_markup('<span %s>%s</span>' % (soort, GLib.markup_escape_text(regel)))
        lb, lh = lay.get_pixel_size()
        x = round(mx - (lb + extra) / 2)
        cr.set_source_rgba(*kleur, 1 if stand else .6)
        cr.move_to(x, y)
        PangoCairo.show_layout(cr, lay)
        return x + lb, y + lh / 2
    for i, deel in enumerate(delen):
        mx, stand = breed * (i + .5), a.accu.get(deel)
        aan = a.kanaal is not None and stand is not None
        eerder = a.doosje_eerder() if deel == 'doosje' else None
        if eerder:
            stand = (eerder[0], eerder[2])
        if deel == 'doosje':
            t.doosje(cr, mx - 48, 36, 96, 70, aan)
        else:
            t.oortje(cr, mx - 32, 6, 104, deel != 'rechts', aan)
        if stand:
            x, y = schrijf('%d%%' % stand[0], 124, 'size="large" weight="bold"', tekst, 34)
            t.accu(cr, x + 7, round(y - 6.5), stand, tekst)
        else:
            schrijf('–', 124, 'size="large" weight="bold"', tekst)
        schrijf(T(DEELNAAM[deel]), 149, 'size="medium"', tekst)
        plek = a.plek(deel)
        if eerder:
            onder = (T('laadde %s') if eerder[2] else '%s') % wanneer(eerder[1])
        elif deel == 'doosje' and stand and stand[1]:
            onder = T('laadt op')
        else:
            onder = T(PLEK[plek]) if plek in PLEK else ''
        if onder:
            schrijf(onder, 169, 'size="small"', zacht)


def standrij(a, zet):
    """Rij knoppen voor de geluidsstanden: (rij, knop per stand, verborgen knop voor 'nog onbekend')."""
    rij, knoppen, eerste = Gtk.Box(), {}, None
    rij.get_style_context().add_class('linked')
    for stand in a.standen:
        k = Gtk.RadioButton(label=T(STANDNAAM[stand]), group=eerste, draw_indicator=False)
        eerste = eerste or k
        k.connect('toggled', lambda w, s=stand: w.get_active() and zet(p.STAND, s))
        rij.pack_start(k, True, True, 0)
        knoppen[stand] = k
    return rij, knoppen, Gtk.RadioButton(group=eerste)


class Venster(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title='AirPods', resizable=False)
        self.set_icon_name('audio-headphones')
        self.app, self.a = app, app.a
        self.kleuren = stijl(self)
        self.vullen = False
        self.gebouwd = None
        self.geluid = None
        self.geluid_bezig = False
        self.bladen = Gtk.Stack(transition_type=Gtk.StackTransitionType.SLIDE_LEFT_RIGHT, vhomogeneous=False,
                                interpolate_size=True)
        self.bladen.add_titled(self.bouw_hoofd(), 'hoofd', 'AirPods')
        self.bladen.add_titled(self.bouw_meer(), 'meer', T('Instellingen'))
        self.bladen.add_titled(self.bouw_algemeen(), 'algemeen', T('Algemeen'))
        vak = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        vak.pack_start(Gtk.StackSwitcher(stack=self.bladen, halign=Gtk.Align.CENTER, margin_top=12), False, False, 0)
        vak.pack_start(self.bladen, True, True, 0)
        self.add(vak)
        vak.show_all()
        signaal = self.a.connect('veranderd', lambda *_: self.vul())
        self.connect('destroy', lambda *_: self.a.disconnect(signaal))
        self.connect('focus-in-event', lambda *_: self.lees_geluid() and False)
        self.toon_db(None)      # na show_all
        self.vul()

    def bouw_hoofd(self):
        vak = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, border_width=20)
        kop = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.naam = label('', 'naam')
        self.status = label('', 'dim-label', wrap=True, max_width_chars=50, justify=Gtk.Justification.CENTER)
        kop.pack_start(self.naam, False, False, 0)
        kop.pack_start(self.status, False, False, 0)
        vak.pack_start(kop, False, False, 0)
        self.plaat = Gtk.DrawingArea()
        self.plaat.set_size_request(460, HOOG)
        self.plaat.connect('draw', lambda w, cr: teken_delen(w, cr, self.a, self.kleuren))
        vak.pack_start(self.plaat, False, False, 0)
        self.standvak = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        vak.pack_start(self.standvak, False, False, 0)
        vak.pack_start(self.vlak(self.bouw_meter(), self.vink('bescherming', 'Gehoorbescherming: onder 80 dB blijven')),
                       False, False, 0)
        vak.pack_start(self.vlak(self.vink('oorstop', 'Pauzeren bij uitdoen of overname'),
                                 self.vink('steel', 'Steel bedient deze computer')), False, False, 0)
        rij = Gtk.Box(spacing=8, homogeneous=True)
        self.verbindknop = self.knop('', lambda *_: self.a.verbind(not self.a.verbonden))
        self.btknop = self.knop(T('Bluetooth-instellingen'), open_bluetooth)
        rij.pack_start(self.verbindknop, True, True, 0)
        rij.pack_start(self.btknop, True, True, 0)
        vak.pack_start(rij, False, False, 0)
        return vak

    def bouw_meter(self):
        """Zoals Koptelefoonniveau op de iPhone: oordeel links, dB rechts en blokjes van 20 tot 110."""
        self.db = None
        vak = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        vak.get_style_context().add_class('rij')
        vak.set_tooltip_text(T('Een schatting uit het geluid en het volume van deze computer; het kan 5 tot 10 dB '
                               'schelen. Geluid van buiten of van een ander apparaat telt niet mee.'))
        vak.pack_start(label(T('Koptelefoonniveau (geschat)'), 'dim-label', xalign=0), False, False, 0)
        rij = Gtk.Box(spacing=7)
        self.dbmerk = Gtk.DrawingArea(valign=Gtk.Align.CENTER)
        self.dbmerk.set_size_request(18, 18)
        self.dbmerk.connect('draw', lambda w, cr: self.db is not None and t.merkje(
            cr, 18, self.dbkleur(), mt.zone(self.db) == 'goed'))
        self.dbwoord, self.dbtekst = label('', 'dbtekst'), label('', 'dbtekst')
        rij.pack_start(self.dbmerk, False, False, 0)
        rij.pack_start(self.dbwoord, False, False, 0)
        rij.pack_end(self.dbtekst, False, False, 0)
        vak.pack_start(rij, False, False, 0)
        self.dbbalk = Gtk.DrawingArea()
        self.dbbalk.set_size_request(-1, 34 + 18)
        self.dbbalk.connect('draw', self.teken_meter)
        vak.pack_start(self.dbbalk, False, False, 2)
        self.dbbalk.connect('map', lambda *_: self.app.meet(True))
        self.dbbalk.connect('unmap', lambda *_: self.app.meet(False))
        self.toon_db(None)
        return vak

    def dbkleur(self):
        return {'goed': t.GROEN, 'hard': t.ORANJE, 'te hard': t.ROOD}[mt.zone(self.db or 0)]

    def teken_meter(self, w, cr):
        b = w.get_allocated_width()
        t.meterblokjes(cr, b, 34, self.db, mt.LAAG, mt.HOOG, mt.HARD, self.dbkleur(), self.kleuren['tekst'])
        n = (mt.HOOG - mt.LAAG) // 5
        stap = b / (n + (n - 1) * .7)
        for db, plek in ((mt.LAAG, 0), (mt.HARD, ((mt.HARD - mt.LAAG) / 5 * 1.7 + .5) * stap), (mt.HOOG, b)):
            lay = w.create_pango_layout('')
            lay.set_markup('<span size="small">%d</span>' % db)
            lb = lay.get_pixel_size()[0]
            cr.set_source_rgb(*self.kleuren['tekst' if db == mt.HARD else 'zacht'])
            cr.move_to(min(b - lb, max(0, plek - lb / 2)), 36)
            PangoCairo.show_layout(cr, lay)

    def toon_db(self, db):
        self.db = db
        self.dbwoord.set_text(T('Er speelt niets') if db is None else
                              {'goed': 'OK', 'hard': T('Hard'), 'te hard': T('Te hard')}[mt.zone(db)])
        self.dbtekst.set_text('' if db is None else '%d dB' % round(db))
        self.dbmerk.set_visible(db is not None)
        self.dbmerk.queue_draw()
        self.dbbalk.queue_draw()

    def bouw_meer(self):
        vak = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, border_width=20)
        # deel dat van het model afhangt
        self.modelvak = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        vak.pack_start(self.modelvak, False, False, 0)
        vak.pack_start(self.kop('Geluid'), False, False, 0)
        self.profielen = None
        self.profiel = Gtk.ComboBoxText()
        self.profiel.connect('changed', self.kies_geluid)
        self.mic = Gtk.ComboBoxText()
        for waarde, tekst in ((p.MIC_AUTO, T('Automatisch')), (p.MIC_LINKS, T('Altijd links')),
                              (p.MIC_RECHTS, T('Altijd rechts'))):
            self.mic.append(str(waarde), tekst)
        self.mic.connect('changed', lambda w: w.get_active_id() and self.zet(p.MICROFOON, int(w.get_active_id())))
        self.micrij = self.rij(T('Microfoon'), self.mic)
        vak.pack_start(self.vlak(self.rij(T('Gebruik'), self.profiel), self.micrij), False, False, 0)
        return vak

    def bouw_algemeen(self):
        vak = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, border_width=20)
        vak.pack_start(self.kop('Over de AirPods'), False, False, 0)
        self.naamveld = Gtk.Entry(max_length=40, width_chars=22)
        self.naamknop = self.knop(T('Wijzigen'), lambda *_: self.a.hernoem(self.naamveld.get_text()))
        self.naamveld.connect('activate', lambda *_: self.a.hernoem(self.naamveld.get_text()))
        self.naamveld.connect('changed', lambda *_: self.naam_kan())
        self.getoonde_naam = None
        naam = Gtk.Box(spacing=6)
        naam.pack_start(self.naamveld, False, False, 0)
        naam.pack_start(self.naamknop, False, False, 0)
        self.firmware = label('–', selectable=True, can_focus=False)
        vak.pack_start(self.vlak(self.rij(T('Naam'), naam), self.rij('Firmware', self.firmware)), False, False, 0)
        vak.pack_start(self.kop('Programma'), False, False, 0)
        self.vertrouwd = Gtk.Switch()
        self.vertrouwd.connect('notify::active', lambda w, _: self.vullen or self.a.vertrouw(w.get_active()))
        rijen = [self.rij(T('Vanzelf verbinden als je het doosje opent'), self.vertrouwd),
                 self.vink('kaart', 'Kaartje tonen als de AirPods verbinden'),
                 self.vink('accumelding', 'Melding bij 20% en 10% accu')]
        if XApp:
            rijen.append(self.vink('paneel', 'Icoontje in het paneel'))
        vak.pack_start(self.vlak(*rijen), False, False, 0)
        return vak

    # ------------------------------------------------ onderdelen
    def kop(self, tekst):
        l = Gtk.Label(xalign=0, margin_top=8)
        l.set_markup('<b>%s</b>' % GLib.markup_escape_text(T(tekst)))
        return l

    def knop(self, tekst, doe):
        w = Gtk.Button(label=tekst)
        w.connect('clicked', doe)
        return w

    def rij(self, tekst, w):
        r = Gtk.Box(spacing=12)
        r.get_style_context().add_class('rij')
        r.pack_start(label(tekst, xalign=0), True, True, 0)
        w.set_valign(Gtk.Align.CENTER)
        r.pack_start(w, False, False, 0)
        return r

    def vlak(self, *rijen):
        """Rijen in een kader met streepjes ertussen, zoals in Systeeminstellingen van Mint."""
        v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        for i, r in enumerate(rijen):
            if i:
                v.pack_start(Gtk.Separator(), False, False, 0)
            v.pack_start(r, False, False, 0)
        kader = Gtk.Frame()
        kader.get_style_context().add_class('view')
        kader.add(v)
        return kader

    def vink(self, sleutel, tekst):
        w = Gtk.Switch(active=self.a.s[sleutel])
        w.connect('notify::active', lambda w, _: self.app.zet(sleutel, w.get_active()))
        return self.rij(T(tekst), w)

    def bouw_model(self):
        """Knoppen voor wat dit model kan."""
        for k in self.modelvak.get_children() + self.standvak.get_children():
            k.destroy()
        self.standknoppen, self.houdvinken, self.tempo = {}, {}, {}
        self.een_oor = None
        if not self.a.standen:
            return
        rij, self.standknoppen, self.geen_stand = standrij(self.a, self.zet)
        self.standvak.pack_start(rij, False, False, 0)

        self.modelvak.pack_start(self.kop('Steel ingedrukt houden wisselt tussen'), False, False, 0)
        rijen = []
        for stand in self.a.standen:
            self.houdvinken[stand] = Gtk.Switch()
            self.houdvinken[stand].connect('notify::active', self.kies_houd)
            rijen.append(self.rij(T(STANDNAAM[stand]), self.houdvinken[stand]))
        self.modelvak.pack_start(self.vlak(*rijen), False, False, 0)
        self.modelvak.pack_start(self.kop('Bediening'), False, False, 0)
        rijen = []
        for wat, tekst, namen in ((p.HOUDTEMPO, 'Duur van ingedrukt houden', ('Standaard', 'Langer', 'Langst')),
                                  (p.DRUKTEMPO, 'Tempo van meermaals drukken', ('Standaard', 'Langzamer', 'Langzaamst'))):
            c = Gtk.ComboBoxText()
            for n in namen:
                c.append_text(T(n))
            c.connect('changed', lambda w, wat=wat: w.get_active() >= 0 and self.zet(wat, w.get_active()))
            rijen.append(self.rij(T(tekst), c))
            self.tempo[wat] = c
        self.een_oor = Gtk.Switch()
        self.een_oor.connect('notify::active', lambda w, _: self.zet(p.EEN_OOR, 1 if w.get_active() else 2))
        rijen.append(self.rij(T('Ruisonderdrukking met één oortje'), self.een_oor))
        self.modelvak.pack_start(self.vlak(*rijen), False, False, 0)
        self.modelvak.show_all()
        self.standvak.show_all()

    # ------------------------------------------------ bijwerken
    def vul(self):
        a = self.a
        self.vullen = True
        if self.gebouwd != a.model:
            self.gebouwd = a.model
            self.bouw_model()
        self.naam.set_text(a.naam or 'AirPods')
        self.status.set_text(statustekst(a))
        self.verbindknop.set_label(T('Loskoppelen') if a.verbonden else T('Verbinden'))
        self.verbindknop.set_visible(bool(a.pad))
        self.verbindknop.set_sensitive(a.bluetooth and not a.bezig)
        stijlen = self.verbindknop.get_style_context()
        (stijlen.remove_class if a.verbonden else stijlen.add_class)('suggested-action')
        self.btknop.set_visible(not a.pad or a.fout == 'sleutel')
        self.vertrouwd.set_active(a.vertrouwd)
        self.vertrouwd.set_sensitive(bool(a.pad))
        self.modelvak.set_sensitive(a.kanaal is not None)
        self.standvak.set_sensitive(a.kanaal is not None)
        self.micrij.set_sensitive(a.kanaal is not None and 'heel' not in a.accu)
        mic = a.waarden.get(p.MICROFOON)
        self.mic.set_active_id(None if mic is None else str(mic))
        self.firmware.set_text(a.firmware or '–')
        if a.naam != self.getoonde_naam:        # anders wis je wat iemand aan het typen is
            self.getoonde_naam = a.naam
            self.naamveld.set_text(a.naam or '')
        self.naamveld.set_sensitive(a.kanaal is not None)
        self.naam_kan()
        if a.standen:
            w = a.waarden
            self.standknoppen.get(w.get(p.STAND), self.geen_stand).set_active(True)
            for stand, v in self.houdvinken.items():
                # niet elk model meldt dit; toon dan je laatste keuze, of wat Apple standaard instelt (6)
                v.set_active(bool(w.get(p.HOUDSTANDEN, a.s['houdstanden'] or 6) & STANDBIT[stand]))
            for wat, c in self.tempo.items():
                c.set_active(w[wat] if w.get(wat) in (0, 1, 2) else -1)
            self.een_oor.set_active(w.get(p.EEN_OOR) == 1)
        self.vullen = False
        self.plaat.queue_draw()
        # geluidskaart verschijnt pas even na het verbinden
        if self.geluid != a.verbonden:
            self.geluid = a.verbonden
            self.lees_geluid()
            GLib.timeout_add(3000, lambda: self.lees_geluid() and False)

    def zet(self, wat, waarde):
        if not self.vullen:
            self.a.zet(wat, waarde)

    def naam_kan(self):
        naam = ' '.join(self.naamveld.get_text().split())
        self.naamknop.set_sensitive(self.a.kanaal is not None and bool(naam) and naam != self.a.naam)

    def kies_houd(self, *_):
        if self.vullen:
            return
        bits = sum(STANDBIT[s] for s, v in self.houdvinken.items() if v.get_active())
        if bin(bits).count('1') < 2:        # met één stand valt er niets te wisselen
            self.vul()
        else:
            self.app.zet('houdstanden', bits)
            self.zet(p.HOUDSTANDEN, bits)

    def lees_geluid(self):
        if self.geluid_bezig:
            return
        if not self.a.mac:
            self.profiel.set_sensitive(False)
            return
        self.geluid_bezig = True
        mac = self.a.mac
        ap.in_draad(lambda: ap.geluid_stand(mac), lambda r: self.toon_geluid(*r))

    def toon_geluid(self, stand, kan):
        self.geluid_bezig = False
        self.vullen = True
        if kan != self.profielen:       # alleen aanbieden wat Linux nu kan
            self.profielen = kan
            self.profiel.remove_all()
            for k, tekst in (('muziek', T('Muziek: beste klank, zonder microfoon')),
                             ('bellen', T('Bellen: met microfoon, mindere klank'))):
                if k in kan:
                    self.profiel.append(k, tekst)
        self.profiel.set_active_id(stand)
        self.profiel.set_sensitive(stand is not None)
        self.vullen = False

    def kies_geluid(self, w):
        if self.vullen or not w.get_active_id():
            return
        bellen, mac = w.get_active_id() == 'bellen', self.a.mac
        ap.in_draad(lambda: ap.zet_geluid(mac, bellen), lambda _: self.lees_geluid())


class Kaart(Gtk.Window):
    """Kaartje dat van onderen opkomt bij het verbinden, zoals op de iPhone."""
    BLIJFT = 7          # seconden, daarna zakt het weg; met de muis erop blijft het staan

    def __init__(self, a):
        super().__init__(type=Gtk.WindowType.POPUP, app_paintable=True, border_width=22)
        self.a = a
        self.stap = self.over = 0
        self.vullen = self.erop = self.gaat_weg = False
        beeld = self.get_screen().get_rgba_visual()
        self.doorzichtig = bool(beeld and self.get_screen().is_composited())
        if self.doorzichtig:
            self.set_visual(beeld)
        self.kleuren = stijl(self)
        self.get_style_context().add_class('kaart')
        vak = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.add(vak)
        vak.pack_start(label(a.naam or 'AirPods', 'naam'), False, False, 0)
        plaat = Gtk.DrawingArea()
        plaat.set_size_request(450, HOOG)
        plaat.connect('draw', lambda w, cr: teken_delen(w, cr, a, self.kleuren))
        vak.pack_start(plaat, False, False, 0)
        self.knoppen = {}
        if a.standen:
            rij, self.knoppen, self.geen = standrij(a, self.zet)
            vak.pack_start(rij, False, False, 0)
        self.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK |
                        Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect('draw', self.achtergrond)
        self.connect('enter-notify-event', lambda *_: setattr(self, 'erop', True))
        self.connect('leave-notify-event', self.muis_weg)
        self.connect('button-press-event', lambda *_: setattr(self, 'gaat_weg', True))
        signaal = a.connect('veranderd', lambda *_: self.vul())
        self.connect('destroy', lambda *_: a.disconnect(signaal))
        vak.show_all()
        self.vul()
        scherm = Gdk.Display.get_default()
        monitor = scherm.get_primary_monitor() or scherm.get_monitor(0)
        self.vlak = monitor.get_workarea()
        self.breed, self.hoog = self.get_preferred_size()[1].width, self.get_preferred_size()[1].height
        self.plaats()
        self.show()
        self.klok = GLib.timeout_add(16, self.beweeg)
        self.connect('destroy', lambda *_: self.klok and GLib.source_remove(self.klok))

    def achtergrond(self, _, cr):
        cr.set_operator(1)          # cairo SOURCE: ook de doorzichtige hoeken zetten
        cr.set_source_rgba(1, 1, 1, 0 if self.doorzichtig else 1)
        cr.paint()
        cr.set_operator(2)          # cairo OVER
        t.rond(cr, .5, .5, self.get_allocated_width() - 1, self.get_allocated_height() - 1, 12)
        cr.set_source_rgb(*self.kleuren['grond'])
        cr.fill_preserve()
        cr.set_source_rgba(*self.kleuren['tekst'], .25)
        cr.set_line_width(1)
        cr.stroke()
        return False

    def muis_weg(self, _, e):
        if e.detail != Gdk.NotifyType.INFERIOR:     # naar een knop op het kaartje telt niet als weg
            self.erop, self.over = False, 0

    def plaats(self):
        v = 1 - (1 - self.stap) ** 3                # snel beginnen, zacht landen
        self.move(self.vlak.x + (self.vlak.width - self.breed) // 2,
                  int(self.vlak.y + self.vlak.height - (self.hoog + 24) * v))
        self.set_opacity(min(1, v * 1.5))

    def beweeg(self):
        if self.gaat_weg:
            self.stap = max(0, self.stap - .06)
            self.plaats()
            if self.stap == 0:
                self.klok = None
                self.destroy()
                return False
        elif self.stap < 1:
            self.stap = min(1, self.stap + .04)
            self.plaats()
        elif not self.erop:
            self.over += .016
            self.gaat_weg = self.over > self.BLIJFT
        return True

    def zet(self, wat, waarde):
        if not self.vullen:
            self.over = 0
            self.a.zet(wat, waarde)

    def vul(self):
        if not self.a.kanaal:
            self.gaat_weg = True
            return
        self.vullen = True
        if self.knoppen:
            self.knoppen.get(self.a.waarden.get(p.STAND), self.geen).set_active(True)
        self.vullen = False
        self.queue_draw()


class Paneel:
    """Icoontje in het paneel met een menu om snel te wisselen."""
    def __init__(self, app):
        self.app, self.a = app, app.a
        self.icoon = XApp.StatusIcon()
        self.icoon.set_name('airpods-linux')
        self.menu = Gtk.Menu()
        self.icoon.set_primary_menu(self.menu)
        self.icoon.set_secondary_menu(self.menu)
        self.a.connect('veranderd', lambda *_: self.vul())
        self.vul()

    def vul(self):
        a = self.a
        self.icoon.set_visible(a.s['paneel'])
        self.icoon.set_icon_name(t.paneelplaatje(a.laagste(), PLAATJES))
        accu = '   '.join('%s %d%%' % (T(DEELNAAM[d]), a.accu[d][0])
                          for d in ('links', 'rechts', 'heel', 'doosje') if a.accu.get(d))
        eerder = a.doosje_eerder()
        if accu and eerder:
            accu += '   %s %d%% (%s)' % (T('Doosje'), eerder[0], wanneer(eerder[1]))
        self.icoon.set_tooltip_text('%s: %s' % (a.naam or 'AirPods', accu or statustekst(a)))
        for k in self.menu.get_children():
            k.destroy()
        self.menu.append(Gtk.MenuItem(label=accu or (T('Verbonden') if a.verbonden else T('Niet verbonden')),
                                      sensitive=False))
        if a.kanaal and a.standen:
            self.menu.append(Gtk.SeparatorMenuItem())
            for stand in a.standen:
                m = Gtk.CheckMenuItem(label=T(STANDNAAM[stand]), draw_as_radio=True,
                                      active=a.waarden.get(p.STAND) == stand)
                m.connect('activate', lambda _, s=stand: a.zet(p.STAND, s))
                self.menu.append(m)
        self.menu.append(Gtk.SeparatorMenuItem())
        if a.pad:
            self.regel(T('Loskoppelen') if a.verbonden else T('Verbinden'), lambda *_: a.verbind(not a.verbonden))
        self.regel(T('Instellingen…'), lambda *_: self.app.toon())
        self.regel(T('Afsluiten'), lambda *_: self.app.quit())
        self.menu.show_all()

    def regel(self, tekst, doe):
        m = Gtk.MenuItem(label=tekst)
        m.connect('activate', doe)
        self.menu.append(m)


def bestanden():
    """Kenmerk van elk programmabestand; verandert als er een andere versie wordt geïnstalleerd."""
    uit = {}
    for n in sorted(os.listdir(MAP)):
        if n.endswith('.py'):
            s = os.stat(os.path.join(MAP, n))
            uit[n] = (s.st_ino, s.st_mtime_ns)
    return uit


class Bijwerker:
    """Roept klaar() aan als het pakket is bijgewerkt en de nieuwe bestanden compleet zijn."""
    RUST = 3            # seconden zonder verdere wijzigingen: dan is dpkg klaar

    def __init__(self, klaar):
        self.klaar, self.klok, self.eerst = klaar, None, bestanden()
        self.wacht = Gio.File.new_for_path(MAP).monitor_directory(Gio.FileMonitorFlags.NONE, None)
        self.wacht.connect('changed', self.gewijzigd)

    def gewijzigd(self, *_):
        if self.klok:
            GLib.source_remove(self.klok)
        self.klok = GLib.timeout_add_seconds(self.RUST, self.kijk)

    def kijk(self):
        self.klok = None
        try:
            nu = bestanden()
            if nu == self.eerst or 'venster.py' not in nu:      # niets nieuws, of het pakket is verwijderd
                return False
            for n in nu:
                with open(os.path.join(MAP, n), encoding='utf-8') as f:
                    compile(f.read(), n, 'exec')
        except (OSError, SyntaxError, ValueError) as e:
            ap.log('nieuwe versie niet bruikbaar: %s' % e)
            return False
        self.klaar()
        return False


class App(Gtk.Application):
    """Eén programma tegelijk: een tweede start opent het venster van het eerste."""
    def __init__(self, airpods=None, app_id='nl.dhype.AirpodsLinux'):
        super().__init__(application_id=app_id, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.a = airpods
        self.venster = self.paneel = self.kaart = None
        self.kaart_getoond = '--bijgewerkt' in sys.argv     # geen kaartje alleen omdat we herstart zijn
        self.herstart = None
        self.meet_mac, self.meter_zichtbaar, self.verlaagd_gemeld = None, False, False

    def do_startup(self):
        Gtk.Application.do_startup(self)
        self.hold()
        for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):    # ook dan de steel netjes teruggeven
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, s, lambda: self.quit() or True)
        self.a = self.a or ap.AirPods(ap.lees_instellingen())
        self.a.connect('accu-laag', self.accu_laag)
        self.a.connect('veranderd', self.misschien_kaart)
        self.meter = mt.Meter(self.toon_db, ap.pactl, lambda: self.a.s['bescherming'], self.verlaagd)
        self.a.connect('veranderd', lambda *_: self.meet())
        self.paneel = Paneel(self) if XApp else None
        self.bijwerker = Bijwerker(self.bijgewerkt)
        self.a.start()

    def do_command_line(self, regel):
        if '--achtergrond' not in regel.get_arguments():
            self.toon()
        return 0

    def bijgewerkt(self):
        ap.log('nieuwe versie geïnstalleerd, herstart')
        self.herstart = ['--bijgewerkt'] + ([] if self.venster else ['--achtergrond'])
        self.quit()

    def toon(self):
        if not self.venster:
            self.venster = Venster(self)
            self.venster.connect('destroy', self.venster_dicht)
        self.venster.present_with_time(Gtk.get_current_event_time())

    def venster_dicht(self, *_):
        self.venster = None
        if not (self.paneel and self.a.s['paneel']):
            self.quit()         # anders blijft er onzichtbaar iets draaien

    def misschien_kaart(self, a):
        """Eén kaartje per verbinding, zodra de accustand bekend is."""
        if not a.verbonden:
            self.kaart_getoond = False
        elif a.kanaal and a.accu and not self.kaart_getoond:
            self.kaart_getoond = True
            if a.s['kaart'] and not self.kaart and not (self.venster and self.venster.is_active()):
                self.kaart = Kaart(a)
                self.kaart.connect('destroy', lambda *_: setattr(self, 'kaart', None))

    def zet(self, sleutel, waarde):
        self.a.s[sleutel] = waarde
        self.a.steel_bij()
        ap.bewaar_instellingen(self.a.s)
        self.a.emit('veranderd')

    def meet(self, zichtbaar=None):
        """Meet als de meter te zien is, en met gehoorbescherming aan altijd zolang de AirPods verbonden zijn."""
        if zichtbaar is not None:
            self.meter_zichtbaar = zichtbaar
        mac = self.a.mac if self.a.verbonden and (self.meter_zichtbaar or self.a.s['bescherming']) else None
        if not self.a.verbonden:
            self.verlaagd_gemeld = False
        if mac != self.meet_mac:
            self.meet_mac = mac
            if mac:
                self.meter.start(mac)
            else:
                self.meter.stop()
                self.toon_db(None)

    def toon_db(self, db):
        if self.venster:
            self.venster.toon_db(db)

    def verlaagd(self, db):
        ap.log('gehoorbescherming: volume %.1f dB lager' % db)
        if not self.verlaagd_gemeld:            # één keer per verbinding is genoeg
            self.verlaagd_gemeld = True
            m = Gio.Notification.new(T('Volume verlaagd'))
            m.set_body(T('Het geluid kwam boven 80 dB. Gehoorbescherming heeft het zachter gezet.'))
            m.set_icon(Gio.ThemedIcon.new('audio-volume-medium'))
            self.send_notification('gehoor', m)

    def accu_laag(self, _, lading):
        m = Gio.Notification.new(T('AirPods bijna leeg'))
        m.set_body(T('Nog %d%%.') % lading)
        m.set_icon(Gio.ThemedIcon.new('battery-caution'))
        self.send_notification('accu', m)

    def do_shutdown(self):
        self.meter.stop()
        self.a.sluit()
        Gtk.Application.do_shutdown(self)


if __name__ == '__main__':
    GLib.set_prgname('airpods-linux')
    app = App()
    code = app.run(sys.argv)
    if app.herstart:            # pas nu: de steel is teruggegeven en alles is afgesloten
        os.execv(sys.executable, [sys.executable, os.path.join(MAP, 'venster.py')] + app.herstart)
    sys.exit(code)
