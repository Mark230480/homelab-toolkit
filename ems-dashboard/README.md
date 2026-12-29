# Dashboard voor het EMS met EMHASS

Een dashboard voor [`ems-emhass-thuisbatterij`](../ems-emhass-thuisbatterij/): wat doet de batterij nu, wat is het plan voor de komende uren, wat kost de stroom en hoeveel bespaar je.

Dit dashboard is gebaseerd op het werk van **maxxie85** ([HA-templates](https://github.com/maxxie85/HA-templates), MIT-licentie). Hij heeft dezelfde batterij (Anker SOLIX Solarbank Max) en ook EMHASS. Ik heb zijn kaarten en hulpsensoren omgezet naar de vaste namen van mijn EMS. Dank je wel, Max!

## Wat zit erin

| Bestand | Wat het doet |
|---|---|
| `packages/ems_dashboard.yaml` | Hulpsensoren: de plan-modus (Ontladen, Laden van net, Vasthouden, Zelfverbruik, Regels-brein), het laatst gestuurde vermogen, het EMHASS-plan als nette lijsten voor de grafiek en de all-in stroomprijs per uur. Plus een automatisering die meteen een nieuw plan maakt als je de minimum SOC verandert. |
| `packages/ems_besparing.yaml` | Besparing in euro's, apart voor zon en batterij, per dag, maand en jaar. |
| `dashboard/thuisbatterij.yaml` | Tegels (laadniveau, plan-modus, net, batterij, plan), twee knoppen (sturing en planning aan/uit), een schuif voor de minimum SOC en de grafiek met het plan. |
| `dashboard/stroomprijs.yaml` | Prijs per uur voor vandaag en morgen, met kleur van goedkoop (groen) naar duur (rood). |
| `dashboard/besparing.yaml` | Besparing vandaag, deze maand en dit jaar, plus een staafgrafiek per dag. |

## Hoe de besparing berekend wordt

Elk moment vergelijkt Home Assistant drie situaties. Het gebruikt daarvoor dezelfde all-in uurprijzen als EMHASS (`sensor.unit_load_cost` voor inkopen, `sensor.unit_prod_price` voor terugleveren):

- **basis:** geen zon en geen batterij. Je koopt al je stroom in.
- **alleen zon:** je koopt in wat de zon niet levert, en je verkoopt wat over is.
- **werkelijk:** wat de P1-meter echt meet.

Besparing zon = basis min alleen zon. Besparing batterij = alleen zon min werkelijk.

Op een dag dat de batterij uit het net laadt, is de batterijbesparing negatief. Bij het ontladen daarna wordt ze positief. Omdat "werkelijk" op de P1-meter gemeten wordt, tellen laadverlies en sluipverbruik van de batterij automatisch mee. Het einde van salderen op 1 januari 2027 gaat vanzelf mee, omdat de prijzen uit `ems_emhass.yaml` komen.

## Installeren

1. Installeer eerst het EMS uit [`ems-emhass-thuisbatterij`](../ems-emhass-thuisbatterij/). Dit dashboard gebruikt de vaste EMS-namen (`sensor.ems_net_vermogen`, `sensor.ems_batterij_soc` en zo verder) en de standaard EMHASS-sensoren. Je hoeft dus geen entiteiten aan te passen.
2. Installeer via **HACS** twee kaarten: [Mushroom](https://github.com/piitaya/lovelace-mushroom) en [Statistics Graph Chart Card](https://github.com/cataseven/Statistics-Graph-Chart-Card).
3. Kopieer de bestanden uit `packages/` naar `/config/packages/` en herstart Home Assistant.
4. Houd de grafieksensoren uit de database (de attributen zijn groot). Zet in `configuration.yaml`:
   ```yaml
   recorder:
     exclude:
       entities:
         - sensor.ems_plan_grafiek
         - sensor.ems_prijzen_grafiek
   ```
5. Ga naar je dashboard, kies **Dashboard bewerken > Kaart toevoegen > Handmatig** en plak de inhoud van een bestand uit `dashboard/`.

## Goed om te weten

- **Prijzen:** de all-in prijs in `ems_dashboard.yaml` gebruikt dezelfde getallen als `ems_emhass.yaml` (energiebelasting, inkoopvergoeding). Pas je die daar aan, doe het dan hier ook.
- **Grafiek:** een stippellijn bij de prijs betekent dat die prijs nog niet bekend is. Het EMS vult zo'n uur met de prijs van hetzelfde uur gisteren, of met een voorspelling als je die aanzet.
- **Knop "Sturing"** zet `input_boolean.ems_emhass_actief` aan of uit. Uit betekent dat het regels-brein het overneemt. **Knop "Planning"** zet het elk kwartier berekenen van het plan aan of uit.
- **Schuif "Minimum laadniveau":** dit is `input_number.ems_soc_min`. EMHASS plant nooit onder deze waarde. Na een wijziging maakt HA binnen een paar seconden een nieuw plan. Anders dan bij maxxie85 verandert deze schuif **niet** de instellingen in de Anker zelf.
- **Niet overgenomen:** de kaart "beste starttijd" voor vaatwasser en wasmachine. Die heeft Home Connect en een slimme stekker op de wasmachine nodig. Kijk bij maxxie85 als je die wel hebt.
