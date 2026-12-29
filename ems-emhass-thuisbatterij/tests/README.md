# Tests voor de EMS-logica

Deze tests controleren automatisch of het EMS de juiste beslissingen neemt. Er is **geen echte batterij** nodig.

## Hoe werkt het?

Elke test start een echte Home Assistant in het geheugen van de computer en laadt de EMS-packages uit `../packages`.
Daarna zet de test een situatie klaar, bijvoorbeeld *"de stroom kost nu -5 ct en de batterij is half vol"*.
Dan kijkt de test wat Home Assistant naar de batterij zou sturen: laden of ontladen, en hoeveel Watt.

De opdrachten aan de Anker worden opgevangen in plaats van verstuurd. Ook EMHASS zelf draait niet: de test zet een
kant-en-klaar plan klaar, zoals EMHASS dat zou publiceren. Zo kan alles draaien op GitHub, bij elke wijziging.

## Wat wordt er getest?

| Bestand | Onderdeel | Voorbeelden |
|---|---|---|
| `test_regels_brein.py` | Het regels-brein (`ems_brein.yaml`) | negatieve prijs, goedkoop uur, dure prijspiek, lege en volle batterij, prijsbewust uit, meter valt weg |
| `test_batterij_uitvoer.py` | Het script dat de batterij aanstuurt en de regelaar (`ems_uitvoer.yaml`) | laden/ontladen/standby, nooit meer dan 3500 W, eerst externe modus, droogloop, de hele keten van prijs tot batterij |
| `test_emhass_sturing.py` | De EMHASS-sturing (`ems_emhass.yaml`) | plan volgen, lege en volle batterij, onderhoudsladen onder 8% en voorrang in goedkoopste uur, de laadgrens van de Anker, fasebewaking L1, wachten op nieuw uurplan, correctie voor het kwartier, plan te oud (30 en 40 minuten), droogloop, laadvloer, planning van 24 en 48 uur, tarieven 2026/2027, prijsvoorspelling, jeroen.nl als bron, geen valse melding bij hard laden |

Afspraak overal: **+ = ontladen** (batterij levert aan het huis), **- = laden**.

## Zelf draaien

Je hebt Python 3.13 nodig.

```bash
cd ems-emhass-thuisbatterij/tests
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
pytest
```

Alles groen = alle situaties gaan goed. Pas je iets aan in een package en wordt een test rood, dan zie je precies
welke situatie nu anders uitpakt. Soms is dat de bedoeling: pas dan ook de test aan.
