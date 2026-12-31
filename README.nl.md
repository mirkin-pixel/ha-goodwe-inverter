# GoodWe-omvormer voor Home Assistant

Leest en bedient een GoodWe-omvormer **zonder accu** (de DT-familie: DT, MS, D-NS en XS) via je eigen netwerk, zonder cloud. [English](README.md)

Ontwikkeld op een GW4K-DT via Modbus TCP. De andere modellen gebruiken dezelfde registers, maar zijn niet getest. Heb je een omvormer met accu, gebruik dan de [integratie van Home Assistant zelf](https://www.home-assistant.io/integrations/goodwe/); deze weigert hem.

## Wat er anders is

| | Die van Home Assistant en van mletenay | Deze |
|---|---|---|
| Na zonsondergang | alles behalve de totalen wordt niet beschikbaar | status **Slaapt**, vermogen 0; "niet beschikbaar" betekent een echt probleem |
| Geen GoodWe-meter | *Huisverbruik* herhaalt de opbrengst | metersensoren worden weggelaten |
| String zonder panelen | sensoren op 0 | standaard uitgeschakeld |
| Storingen | een getal | sensor **Storing** met de redenen bij naam |
| Vermogen begrensd | een getal of tekst | sensor **Vermogen begrensd** met de redenen, zoals een te hoge netspanning |
| Gewijzigd in de SolarGo-app | zichtbaar na een herstart | zichtbaar binnen vijf minuten |
| Mislukte opdracht | fout in het logboek | duidelijke melding, en de instelling wordt teruggelezen |
| Taal | Engels | Engels en Nederlands |

Uit de versie van mletenay komen de schakelaar voor de teruglevergrens, de knoppen voor starten en stoppen, de opties voor het uitlezen en de acties `get_parameter` en `set_parameter`.

## Installatie

1. Geef de dongle een vast adres en zorg dat Home Assistant erbij kan: TCP-poort 502, of UDP-poort 8899 bij oudere dongles. Op een ander VLAN is daar een firewallregel voor nodig.
2. Voeg `https://github.com/mirkin-pixel/ha-goodwe-inverter` in de Marketplace (HACS vóór Home Assistant 2026.11) toe als aangepaste repository van het type *Integratie*, download hem en herstart. Of kopieer `custom_components/goodwe` naar je configuratiemap.
3. **Instellingen → Apparaten & diensten → Integratie toevoegen → GoodWe**, en vul het adres in.

### Overstappen van een andere GoodWe-integratie

Deze neemt dezelfde plek in (`goodwe`) en gebruikt dezelfde unieke ID's. Instellingen, namen en geschiedenis horen dus behouden te blijven. Maak wel eerst een back-up.

- **Van die van mletenay:** verwijder de *download* in de Marketplace, **niet** de integratie onder Apparaten & diensten. Installeer deze en herstart daarna één keer.
- **Van die van Home Assistant zelf:** installeer deze en herstart.

Sensoren die deze versie weglaat, zoals die van een ontbrekende meter, blijven staan als "niet meer geleverd"; die kun je verwijderen. Terug kan op dezelfde manier.

## Energiedashboard

Kies **Totale opbrengst** als zonneproductie. Gebruik voor afname en teruglevering je slimme meter.

## Eigen verbruik

Kies onder *Configureren* de vermogenssensoren van je slimme meter, afname en teruglevering, of één sensor die negatief wordt bij teruglevering. Je krijgt dan *Verbruik in huis*, *Zonnestroom zelf gebruikt* en het aandeel in procenten.

## Netspanning en storingen

*Netspanning hoog* gaat aan vanaf 250 V op een van de fasen; die grens pas je aan onder *Configureren*. Omvormers schakelen uit rond 253 V. *Storingslogboek* legt vast wanneer een storing of begrenzing begint en eindigt, met de reden en de duur.

## Teruglevergrens

*Teruglevergrens actief* zet de grens aan, *Teruglevergrens* stelt hem in: in procenten bij driefasemodellen, in watt bij eenfasemodellen.

> [!WARNING]
> Wat het percentage precies betekent, is niet geverifieerd: de GW4K-DT geeft 200 terwijl de grens uitstaat. Zonder GoodWe-meter weet de omvormer niet wat er naar het net gaat, dus waarschijnlijk begrenst hij dan de productie. Probeer het op een zonnige dag en let op *Geleverd vermogen* voordat je het automatiseert. Instellingen staan mogelijk in geheugen dat slijt, dus pas de grens niet om de paar seconden aan.

## Acties

`goodwe.get_parameter` geeft een instelling terug, `goodwe.set_parameter` wijzigt er een. Die laatste schrijft rechtstreeks naar de omvormer: een verkeerde waarde kan hem stilleggen of beschadigen.

## Problemen oplossen

- **Geen antwoord:** controleer het adres, de firewall en of Modbus TCP aanstaat in de dongle. 's Nachts komt er geen antwoord; na een herstart in het donker komen de entiteiten 's ochtends terug.
- **SEMS-app mist gegevens:** zet het interval onder *Configureren* op 30 seconden of meer.
- **Iets anders:** open een issue met het diagnosebestand. Adres en serienummer staan daar niet in.
