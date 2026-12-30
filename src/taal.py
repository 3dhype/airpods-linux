# SPDX-License-Identifier: GPL-3.0-or-later
"""Taal van het programma: Nederlands als de computer dat is, anders Engels."""
import os

EN = {
    'Uit': 'Off', 'Transparant': 'Transparency', 'Adaptief': 'Adaptive', 'Ruisonderdrukking': 'Noise cancellation',
    'Links': 'Left', 'Rechts': 'Right', 'Doosje': 'Case', 'Koptelefoon': 'Headphones',
    'om %s': 'at %s', 'gisteren': 'yesterday',
    'laadde %s': 'charging %s', 'laadt op': 'charging',
    'in je oor': 'in ear', 'uit je oor': 'out of ear', 'in het doosje': 'in the case',
    'Geluid om je heen': 'Sound around you', 'Geluid': 'Sound', 'Bediening': 'Controls', 'Programma': 'Program',
    'Muziek: beste klank, zonder microfoon': 'Music: best sound, no microphone',
    'Bellen: met microfoon, mindere klank': 'Calls: with microphone, lower quality',
    'Pauzeren bij uitdoen of overname': 'Pause when removed or taken over',
    'Koptelefoonniveau (geschat)': 'Headphone level (estimated)', 'Er speelt niets': 'Nothing is playing',
    'Gehoorbescherming: onder 80 dB blijven': 'Hearing protection: stay below 80 dB',
    'Volume verlaagd': 'Volume lowered',
    'Het geluid kwam boven 80 dB. Gehoorbescherming heeft het zachter gezet.':
        'The sound went above 80 dB. Hearing protection turned it down.',
    'Hard': 'Loud', 'Te hard': 'Too loud',
    'Een schatting uit het geluid en het volume van deze computer; het kan 5 tot 10 dB '
    'schelen. Geluid van buiten of van een ander apparaat telt niet mee.':
        'An estimate from the sound and volume of this computer; it can be off by 5 to 10 dB. '
        'Ambient sound and sound from other devices are not included.',
    'Instellingen': 'Settings', 'Gebruik': 'Use for',
    'Steel ingedrukt houden wisselt tussen': 'Press and hold the stem to switch between',
    'Kies er minstens twee.': 'Choose at least two.',
    'Ruisonderdrukking met één oortje': 'Noise cancellation with one earbud',
    'Tempo van meermaals drukken': 'Speed for repeated presses', 'Duur van ingedrukt houden': 'Press and hold duration',
    'Microfoon': 'Microphone', 'Automatisch': 'Automatic', 'Altijd links': 'Always left',
    'Altijd rechts': 'Always right', 'Algemeen': 'General', 'Over de AirPods': 'About the AirPods',
    'Naam': 'Name', 'Wijzigen': 'Change',
    'Standaard': 'Default', 'Langzamer': 'Slower', 'Langzaamst': 'Slowest',
    'Langer': 'Longer', 'Langst': 'Longest',
    'Vanzelf verbinden als je het doosje opent': 'Connect automatically when you open the case',
    'Melding bij 20% en 10% accu': 'Notify at 20% and 10% battery', 'Icoontje in het paneel': 'Panel icon',
    'Steel bedient deze computer': 'Stem controls this computer',
    'Verbonden, in gebruik op deze computer': 'Connected, in use on this computer',
    'Verbonden, in gebruik op een ander apparaat': 'Connected, in use on another device',
    'Kaartje tonen als de AirPods verbinden': 'Show a card when the AirPods connect',
    'Verbinden': 'Connect', 'Loskoppelen': 'Disconnect', 'Sluiten': 'Close', 'Bezig…': 'Working…',
    'Bluetooth-instellingen': 'Bluetooth settings', 'Instellingen…': 'Settings…', 'Afsluiten': 'Quit',
    'Bluetooth staat uit.': 'Bluetooth is off.',
    'Geen gekoppelde AirPods gevonden. Koppel ze eerst bij Bluetooth-instellingen.':
        'No paired AirPods found. Pair them first in Bluetooth settings.',
    'Verbonden': 'Connected', 'Niet verbonden': 'Not connected',
    'Verbonden, wachten op de AirPods…': 'Connected, waiting for the AirPods…',
    'Verbinden lukte niet. Open het doosje of doe de oortjes in, en probeer het nog eens.':
        'Could not connect. Open the case or put the earbuds in and try again.',
    'De AirPods weigeren de verbinding. Doe ze in je oren en probeer het nog eens. Blijft het zo? '
    'Verwijder ze dan bij Bluetooth-instellingen en koppel ze opnieuw: open het doosje en houd het '
    'knopje achterop ingedrukt tot het lampje wit knippert.':
        'The AirPods refuse the connection. Put them in your ears and try again. Still not working? '
        'Then remove them in Bluetooth settings and pair them again: '
        'open the case and hold the button on the back until the light flashes white.',
    'AirPods bijna leeg': 'AirPods battery low', 'Nog %d%%.': '%d%% left.',
}


def _taal():
    for k in ('LANGUAGE', 'LC_ALL', 'LC_MESSAGES', 'LANG'):
        v = os.environ.get(k)
        if v:
            return v.split(':')[0][:2]
    return 'en'


NL = _taal() == 'nl'


def T(tekst):
    return tekst if NL else EN.get(tekst, tekst)
