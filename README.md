# airpods-linux

**Nederlands** · [English](README.en.md)

Bediening voor **Apple AirPods** op Linux, gemaakt voor Linux Mint met Cinnamon (X11). Het programma is Nederlands op
Nederlandse systemen en Engels op alle andere, en gebruikt de kleuren en knoppen van je eigen thema.

![Venster](afbeeldingen/venster.png)

## Wat het kan

- **Kaartje** dat opkomt als de AirPods verbinden, met de accu van links, rechts en het doosje.
- **Ruisonderdrukking, transparant en uit**, vanuit het kaartje, het paneel of het venster.
- **Pauzeren** als je een oortje uitdoet, en verdergaan als je het weer indoet. Vallen de AirPods weg of neemt een ander
  apparaat ze over, dan pauzeert alles ook, zodat de speakers het niet overnemen. Dit werkt voor spelers die Linux kan
  bedienen (MPRIS), zoals Spotify en Firefox.
- **Steel**: één, twee of drie keer drukken is pauze, volgende of vorige op deze computer, zolang die de AirPods het
  laatst gebruikte.
- **Steel ingedrukt houden**: kies waartussen je wisselt en hoe lang je drukt.
- **Naam, microfoon en firmware**: geef de AirPods een andere naam, kies welk oortje de microfoon gebruikt en bekijk de
  firmwareversie.
- **Geluidsniveau**: een geschatte dB-meter voor wat deze computer afspeelt. AirPods geven zelf geen niveau door, dus het
  kan 5 tot 10 dB schelen: een indicatie.
- **Gehoorbescherming** (zelf aan te zetten): komt het geschatte niveau boven 80 dB, dan gaat het volume vanzelf omlaag. Het
  gaat niet vanzelf weer omhoog.
- **Accu**: een icoontje in het paneel en een melding bij 20% en 10%.

![Kaartje](afbeeldingen/kaartje.png)

## Wat getest is

Alleen de **eerste AirPods Pro** zijn echt getest, op Linux Mint 22: accu, geluidsstanden, oordetectie en pauzeren bij
overname door een ander apparaat. Nog niet bevestigd op echte AirPods: drukken op de steel, de instellingen voor ingedrukt
houden, de belstand met microfoon, de microfoonkeuze, de naam wijzigen, de firmwareversie en geoptimaliseerd opladen. Andere modellen staan erin op basis van de protocolbeschrijving.

## Installeren

Koppel de AirPods eerst bij Bluetooth. Bouw en installeer daarna het pakket:

    ./maak-deb.sh
    sudo apt install ./uit/airpods-linux_2.4.2_all.deb

Start **AirPods** daarna vanuit het menu. Bij het inloggen en na een update start het vanzelf.

## Goed om te weten

- **Het doosje** meldt zich alleen als er een oortje in zit. Daarna zie je de laatste stand met het tijdstip. Opladen wordt
  zo nodig afgeleid uit een stijgend percentage.
- **Pauzeert Firefox niet?** Start het programma vanuit het menu en niet vanuit de terminal van een afgeschermd programma.
- **Alleen Bellen, of geen muziek na het verbinden?** Linux en de AirPods beginnen soms tegelijk met verbinden. Het
  programma verbindt dan zelf één keer opnieuw. Blijft het gebeuren, zet dan in `/etc/bluetooth/main.conf`
  `ReconnectAttempts=0` onder `[Policy]` en herstart Bluetooth met `sudo systemctl restart bluetooth`. Dit geldt voor alle
  Bluetooth-geluidsapparaten: Linux verbindt ze dan niet meer zelf opnieuw als ze wegvallen.
- **Geen geluid** na het verbinden? Dan kan WirePlumber vastzitten: `systemctl --user restart wireplumber`.
- Instellingen staan in `~/.config/airpods-linux/`. De steelinstellingen staan in de AirPods zelf.
- Het logboek van overnames, pauzes en steeldrukken staat in `~/.cache/airpods-linux/logboek`.

## Werking

`src/airpods.py` volgt BlueZ via D-Bus en opent het besturingskanaal van Apple (L2CAP 0x1001). `src/protocol.py` vertaalt
de berichten. De protocolbeschrijving komt van [LibrePods](https://github.com/kavishdevar/librepods) en
[apple-wireshark](https://github.com/pabloaul/apple-wireshark); er is geen code uit overgenomen.

- `./controleer.sh pakket`: alle controles, en het pakket bouwen.
- `test/proefstart.sh <map>`: starten met nagebootste AirPods en schermafdrukken maken.
- `test/proef-update.sh`: een update nabootsen.

## Ook van 3dhype

- [intuos4-linux](https://github.com/3dhype/intuos4-linux): knoppen, ring en schermpjes van de Wacom Intuos4
- [magicmouse-linux](https://github.com/3dhype/magicmouse-linux): snelheid, scrollen en accu van de Apple Magic Mouse

## Licentie

GPL-3.0 of later. Niet gemaakt of goedgekeurd door Apple. AirPods is een merk van Apple Inc.
