# SPDX-License-Identifier: GPL-3.0-or-later
"""Berichten van en naar AirPods (Apple Accessory Protocol, L2CAP-kanaal 0x1001).

Alleen bytes erin en eruit, geen Bluetooth. De beschrijving van het protocol komt uit de
documentatie van LibrePods (https://github.com/kavishdevar/librepods). Geoptimaliseerd laden, de microfoonkeuze, de
naam en de firmwareversie komen uit apple-wireshark (https://github.com/pabloaul/apple-wireshark).
"""
import re

PSM = 0x1001
HANDDRUK = bytes.fromhex('00000400010002000000000000000000')
MELDINGEN = bytes.fromhex('040004000f00ffffffffff')
EXTRA = bytes.fromhex('040004004d00d700000000000000')       # zet Adaptief vrij op nieuwere modellen
KOP = bytes.fromhex('04000400')

UIT, RUIS, TRANSPARANT, ADAPTIEF = 1, 2, 3, 4
IN_OOR, UIT_OOR, IN_DOOSJE = 0, 1, 2
LADEN, ONTLADEN, WEG, SLIM_LADEN = 1, 2, 4, 5      # 5: geoptimaliseerd opladen

# instellingen die in de AirPods zelf zitten
MICROFOON = 0x01
MIC_AUTO, MIC_RECHTS, MIC_LINKS = 0, 1, 2
STAND, DRUKTEMPO, HOUDTEMPO, HOUDSTANDEN, EEN_OOR = 0x0D, 0x17, 0x18, 0x1A, 0x1B
STEELDOOR = 0x39                    # welke drukken de AirPods aan ons doorgeven in plaats van zelf af te handelen
EENMAAL, TWEEMAAL, DRIEMAAL = 5, 6, 7
STIL, GESPREK, MEDIA = 0, 1, 2      # waarvoor een apparaat de AirPods gebruikt
DELEN = {1: 'heel', 2: 'rechts', 4: 'links', 8: 'doosje'}

# apparaatnummer: (naam, standen voor geluid)
_GEEN, _DRIE, _VIER = (), (UIT, TRANSPARANT, RUIS), (UIT, TRANSPARANT, ADAPTIEF, RUIS)
MODELLEN = {
    0x2002: ('AirPods', _GEEN), 0x200F: ('AirPods 2', _GEEN), 0x2013: ('AirPods 3', _GEEN),
    0x2019: ('AirPods 4', _GEEN), 0x201B: ('AirPods 4 (ANC)', _VIER),
    0x200A: ('AirPods Max', _DRIE), 0x201F: ('AirPods Max (USB-C)', _DRIE),
    0x200E: ('AirPods Pro', _DRIE), 0x2014: ('AirPods Pro 2', _VIER),
    0x2024: ('AirPods Pro 2 (USB-C)', _VIER), 0x2027: ('AirPods Pro 3', _VIER),
}


def model(modalias):
    """Apparaatnummer uit een modalias als 'bluetooth:v004Cp200EdC12C', of None als het geen AirPods zijn."""
    m = (modalias or '').lower()
    if not m.startswith('bluetooth:v004cp'):
        return None
    try:
        nummer = int(m[16:20], 16)
    except ValueError:
        return None
    return nummer if nummer in MODELLEN else None


def opdracht(wat, waarde, tweede=0):
    return KOP + bytes((9, 0, wat, waarde, tweede, 0, 0))


def hernoem(naam):
    b = naam.encode()
    return KOP + b'\x1a\x00\x01' + len(b).to_bytes(2, 'little') + b


def lees(d):
    """Vertaalt een bericht naar (soort, inhoud), of None als het onbekend of beschadigd is."""
    if len(d) < 7 or not d.startswith(KOP):
        return None
    soort = d[4] | d[5] << 8
    if soort == 4:
        n = d[6]
        if not n or len(d) < 7 + 5 * n:
            return None
        accu = {}
        for i in range(n):
            deel, _, lading, status, _ = d[7 + 5 * i:12 + 5 * i]
            if deel in DELEN:
                heeft = status != WEG and lading <= 100
                accu[DELEN[deel]] = (lading, status in (LADEN, SLIM_LADEN)) if heeft else None
        return 'accu', accu
    if soort == 6 and len(d) >= 8:
        return 'oren', (d[6], d[7])
    if soort == 0x0E and len(d) >= 13:
        return 'bron', (d[11:5:-1].hex(':').upper(), d[12])
    if soort == 0x19 and len(d) >= 8:
        return 'steel', d[6]
    if soort == 0x1D:
        # teksten met een nul erachter: naam, model, maker, serienummer, firmware, ...
        delen = d[11:].split(b'\0', 5)
        if len(delen) == 6 and re.fullmatch(rb'[\w.-]{1,40}', delen[4]):
            return 'info', (delen[0].decode('utf-8', 'replace'), delen[4].decode('ascii'))
        return None
    if soort == 9 and len(d) >= 8:
        return 'instelling', (d[6], d[7])
    return None


class Oorstop:
    """Beslist wanneer de muziek moet stoppen en weer verder mag."""
    def __init__(self):
        self.vorige = None
        self.gestopt_bij = None         # aantal oortjes in toen we pauzeerden

    def nieuw(self, oren):
        """Geeft 'pauze', 'verder' of None."""
        n = sum(o == IN_OOR for o in oren)
        vorige, self.vorige = self.vorige, n
        if vorige is None or n == vorige:
            return None
        if n < vorige:
            if self.gestopt_bij is None:
                self.gestopt_bij = vorige
            return 'pauze'              # ook als je na het eerste oortje zelf weer op afspelen drukte
        elif self.gestopt_bij is not None and n >= self.gestopt_bij:
            self.gestopt_bij = None
            return 'verder'
        return None
