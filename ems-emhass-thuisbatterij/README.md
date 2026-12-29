# EMS voor een thuisbatterij met EMHASS en Home Assistant

Een compleet energiemanagementsysteem (EMS) in Home Assistant packages. **EMHASS** berekent elk kwartier het beste laad- en ontlaadplan op basis van dynamische stroomprijzen, de zonprognose en je eigen verbruik. Home Assistant voert dat plan uit op de batterij, met veiligheden, bewaking en een terugval.

Gebouwd en dagelijks in gebruik met een **Anker SOLIX Solarbank Max AC**, zonnepanelen op een **SolarEdge**-omvormer, een **P1-meter** en een **dynamisch energiecontract**. Met de vertaallaag (`ems_bronnen.yaml`) is het aan te passen aan andere batterijen en sensoren.

> **Let op:** dit stuurt een echte batterij aan. Begin met de sturing **uit** (`input_boolean.ems_emhass_actief` en `ems_actief` uit), kijk een paar dagen mee in de plannen en zet hem pas daarna aan. Gebruik op eigen risico.

## Hoe het in elkaar zit

```
 prijzen (EnergyZero / ENTSO-e) ─┐
 zonprognose (Solcast / Forecast.Solar) ─┼─► ems_bronnen ─► ems_emhass ──► EMHASS (plan per kwartier)
 P1-meter, PV, batterij ─────────┘               │                │
 eigen verbruik (geleerd) ◄── ems_verbruik        │                ▼
                                                 │        ems_uitvoer: script "EMS batterij zetten"
 ems_helpers (instellingen) ─────────────────────┘                │
 ems_brein (regels-brein, terugval) ──────────────────────────────┤
 ems_bewaking (meldingen bij problemen) ◄──────────────────────────┘
```

| Package | Wat het doet |
|---|---|
| `ems_bronnen.yaml` | **Vertaallaag.** Koppelt je eigen sensoren (prijs, net, zon, batterij) aan vaste EMS-namen. Bij een andere batterij of meter pas je **alleen dit bestand** aan. |
| `ems_helpers.yaml` | Alle instellingen en schakelaars: SOC-grenzen, max. laad- en ontlaadvermogen, marges, rendement, batterijcapaciteit. |
| `ems_emhass.yaml` | Het hoofdbrein: prijzen ophalen, het verbruiksprofiel leren, elk kwartier een EMHASS-plan berekenen en de batterij volgens het plan sturen. Plus onderhoudsladen, een prijsslot en veiligheden. |
| `ems_uitvoer.yaml` | Het script dat de batterij echt aanstuurt (modus, richting, vermogen), plus een watchdog. |
| `ems_brein.yaml` | Een eenvoudig regels-brein als terugval (goedkoop laden, duur ontladen), alleen rekenwerk. |
| `ems_verbruik.yaml` | Leert je dagverbruik (gemiddelde over 14 dagen). |
| `ems_bewaking.yaml` | Waarschuwt (push en HA-melding) als het plan oud wordt, de batterij niet reageert of HA het plan niet volgt. |

## Belangrijke ontwerpkeuzes (lessen uit de praktijk)

- **Twee breinen, één aan tegelijk:** een interlock zorgt dat EMHASS en het regels-brein nooit samen sturen.
- **Plan te oud, batterij in rust:** na 30 minuten zonder vers plan stopt de sturing, na 40 minuten gaat EMHASS uit en staat de batterij op 0 W.
- **Planbedrag corrigeren voor het restant van het uur:** EMHASS rekent elk kwartier alsof er nog een heel uur te gaan is. Zonder correctie laad je maar ~68% van het geplande vermogen.
- **Begrenzen op wat de batterij nú toelaat:** de Anker-integratie geeft een wisselende maximale laad- en ontlaadwaarde (afhankelijk van de SOC). Elke opdracht daarboven wordt geweigerd. De sturing begrenst daarom op dat attribuut.
- **Slijtagekosten meegeven** (3 ct/kWh), zodat EMHASS geen ritjes plant die netto niets opleveren.
- **Laad- en ontlaadrendement meegeven** (0,9 per kant, ~81% heen en terug, zelf gemeten). EMHASS rekent anders met 0,95 per kant en plant dan ritjes die het verlies niet terugverdienen.
- **Prijsslot:** na ontladen op een duur moment niet meteen bijladen, maar pas in een goedkoop uur.
- **Onderhoudsladen:** onder 12% SOC laden tot 18%, in het goedkoopste uur (minimaal 1500 W, ook als het plan minder vraagt of het prijsslot dicht is), of direct onder 8%. Eenmaal begonnen onder 8% laadt hij in één keer door tot 18%, anders blijft hij rond de 8% aan en uit gaan.
- **Wachten op het nieuwe uurplan:** op het hele uur wacht de sturing maximaal 90 seconden op het nieuwe plan en houdt zolang de laatste opdracht vast.
- **Fasebewaking L1** (`input_number.ems_fase_limiet`, standaard 22 A): begrenst elke vorm van laden, zodat de fase waarop de batterij zit niet overbelast raakt. Ontladen wordt niet begrensd. Dit is een extra hulp in software, geen vervanging voor een goede groep en zekering. Ontbreekt `sensor.p1_meter_power_phase_1`, dan werkt deze bewaking niet.
- **Morgenprijzen pas na 14:05 ophalen:** eerder bestaan ze niet en krijg je foutmeldingen.
- **Zonder salderen vanaf 2027:** de terugleververgoeding gaat automatisch mee. Alle tarieven staan als variabelen bovenin `prijs_in` en `prijs_uit`.
- **Laadvloer** (`input_number.ems_laadvloer`, advies 500 W): laden met weinig vermogen kost veel verlies. Gemeten op dezelfde batterij: 200 W haalt ~79% rendement, 1000-2000 W ~92%. Zonoverschot laden start pas boven de laadvloer, en een klein laadplan wordt laden op de laadvloer. 0 = uit. Idee en metingen van maxxie85.
- **48 uur vooruit plannen** (`input_number.ems_emhass_horizon`, 24 of 48): zo ziet EMHASS ook een goedkoop weekend na dure werkdagen. Prijzen die nog niet bekend zijn, worden gevuld met dezelfde uren van gisteren, of met een voorspelling (zie hieronder). Elk kwartier komt er een nieuw plan, dus de echte prijzen nemen het vanzelf over.
- **Prijsvoorspelling voor onbekende uren** (`input_boolean.ems_emhass_prijsvoorspelling`, standaard uit): gebruikt het voorspelde daggemiddelde van [stroomvoorspeller.nl](https://stroomvoorspeller.nl) (gratis, geen sleutel, CC-BY 4.0) in plaats van een kopie van gisteren.
- **jeroen.nl als extra bron** (standaard uit): met een eigen API-sleutel van [jeroen.nl](https://jeroen.nl) kun je de prijsvoorspelling (`input_select.ems_emhass_prijsbron`) en de zonvoorspelling voor je eigen dak (`input_select.ems_emhass_zonbron`) daarvandaan halen. Er wordt pas iets opgehaald als je `jeroen_nl` kiest. Valt de bron weg, dan neemt de standaardbron het over.

De volledige versiegeschiedenis met de reden van elke wijziging staat bovenaan `ems_emhass.yaml`.

## Bijwerken vanaf v2.9

1. Zet eerst twee nieuwe regels in je `secrets.yaml`: `jeroen_prijzen_url` en `jeroen_zon_url` (zie [`secrets.example.yaml`](secrets.example.yaml)). **Ook als je jeroen.nl niet gebruikt:** zonder deze regels laadt Home Assistant het pakket niet.
2. Schrijf je eigen aanpassingen op (tarieven, namen van sensoren) en neem ze over in de nieuwe bestanden.
3. Controleer de configuratie in Home Assistant en herstart daarna.

De nummers 2.8 en 2.9 betekenden hier eerst iets anders dan bij mij thuis. Vanaf v3.6 loopt de nummering gelijk: de laadvloer en 48 uur vooruit heten nu 3.2, het rendement 3.3.

## Getest

De beslislogica heeft automatische tests: negatieve prijs, lege en volle batterij, een dure prijspiek, een plan dat te oud
is, droogloop en meer. Ze draaien op GitHub bij elke wijziging, in een echte Home Assistant maar zonder echte batterij.
Zie [`tests/`](tests/README.md).

## Benodigd

- Home Assistant met **packages** aan:
  ```yaml
  homeassistant:
    packages: !include_dir_named packages
  ```
- Add-on **EMHASS**. De URL `http://5b918bf2-emhass:5000` in `ems_emhass.yaml` is de standaardnaam van die add-on.
- `secrets.yaml`: zie [`secrets.example.yaml`](secrets.example.yaml).
- Integraties: **EnergyZero** (prijzen; ENTSO-e als reserve), **Solcast** en/of **Forecast.Solar**, je P1-meter, je omvormer en je batterij.
- Eén UI-helper: *Integraal-sensor* "EMS huisverbruik energie" op `sensor.ems_huisverbruik_vermogen`.

## Aanpassen aan jouw huis

1. Zet de packages in `config/packages/`.
2. Open `ems_bronnen.yaml` en vervang elke externe sensor door die van jou (Ontwikkelaarstools → Statussen).
3. Pas in `ems_uitvoer.yaml` de drie batterij-entiteiten aan (modus, richting, vermogen). Die verschillen per merk.
4. Vervang `notify.mobile_app_jouw_telefoon` door de notify-service van je telefoon.
5. Zet in `secrets.yaml` je `emhass_bearer`, het `energyzero_config_entry` van je EnergyZero-integratie en de twee regels voor jeroen.nl (zie [`secrets.example.yaml`](secrets.example.yaml)).
6. **Contractprijzen en fase:** in `ems_emhass.yaml` staan bij `AANPASSEN` de energiebelasting, inkoopvergoeding en terugleverkosten. De vergoedingen zijn ronde voorbeeldbedragen. Vul de tarieven van je eigen contract in, anders rekent EMHASS met verkeerde prijzen. Gebruik je het dashboard, pas ze dan ook aan in `ems_dashboard.yaml`. Zit je batterij niet op fase L1 of heet je fasesensor anders, vervang dan `sensor.p1_meter_power_phase_1`, en stel `input_number.ems_fase_limiet` (de `initial`-waarde) af op je eigen zekering.
7. Stel de waarden in `ems_helpers.yaml` in via je dashboard: batterijcapaciteit, SOC min/max, max. vermogen.
8. Laat het verbruiksprofiel een paar weken leren. Het startprofiel is een algemeen voorbeeld.
9. Kijk eerst mee met de sturing **uit**, en zet hem daarna aan.

Vragen of verbeteringen: open een Issue.
