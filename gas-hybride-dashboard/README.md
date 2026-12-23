# Dashboard voor Gas & Hybride verwarming (Airco vs CV-ketel)

Een Home Assistant-package, Lovelace-dashboard en optioneel Grafana-dashboard voor hybride verwarmen met een airco naast een CV-ketel. Het rekent live uit of verwarmen met de airco of met gas op dit moment goedkoper is per kWh warmte, houdt dagelijks je gaskosten bij en uploadt optioneel elke nacht je gasmeterstand naar [MinderGas.nl](https://www.mindergas.nl/).

Het HA-dashboard gebruikt uitsluitend **standaard Home Assistant-kaarten** (Sections-weergave, Tile, Entities, History Graph en optioneel een Grafana-iframe). Je hebt dus geen HACS-kaarten nodig.

## Wat zit erin

| Bestand | Wat het doet |
|---|---|
| [`packages/mindergas_hybride.yaml`](packages/mindergas_hybride.yaml) | Template-sensoren voor all-in gasprijs, geschatte airco-COP (op basis van buitentemperatuur), warmteprijs Airco vs CV-ketel (€/kWh), goedkoopste keuze, besparing in % en gaskosten vandaag. Plus 3 instelbare helpers en 3 automatiseringen (MinderGas-upload om 00:05, melding bij hoog gasverbruik op een warme dag en zondag-overzicht). |
| [`dashboard/gas_hybride.yaml`](dashboard/gas_hybride.yaml) | Home Assistant-dashboard met twee tabbladen: **Gas & Hybride** (advies, verbruik/kosten, live prijzen/helpers, 24u warmteprijs- en 48u gasgrafiek) en **Grafana** (ingebed overzicht van CV-ketel en gasverbruik). |
| [`grafana/cv-ketel-en-gasverbruik.json`](grafana/cv-ketel-en-gasverbruik.json) | Optioneel Grafana-dashboard (InfluxDB 1.8) voor gas per uur/dag, m³ per graaddag (basis 15 °C), branduren, ketelstook-tijdlijn en energiehandtekening. |
| [`secrets.example.yaml`](secrets.example.yaml) | Voorbeeld voor `mindergas_token` in `secrets.yaml`. |

## Hoe het break-even-advies werkt

- **Warmteprijs Airco (€/kWh warmte)** = all-in stroomprijs / geschatte COP. De COP wordt stapsgewijs geschat uit de buitentemperatuur (`2,0` bij ≤ -10 °C oplopend naar `4,2` bij > 15 °C).
- **Warmteprijs CV-ketel (€/kWh warmte)** = all-in gasprijs / (verbrandingswaarde × ketelrendement). Standaard `9,77 kWh/m³` (Gronings/G-gas) × `0,90` rendement.
- **Instelbaar op het dashboard:** gasopslag/energiebelasting per m³, ketelrendement en verbrandingswaarde pas je direct op het dashboard aan.

## Installeren

1. Kopieer `packages/mindergas_hybride.yaml` naar `/config/packages/` (vereist `packages: !include_dir_named packages` in `configuration.yaml`).
2. Pas in `mindergas_hybride.yaml` de externe sensoren aan op jouw eigen Home Assistant-entiteiten:
   - `sensor.gas_market_price_current_hour_market_price` (dynamische gasprijs)
   - `sensor.stroomprijzen_current_electricity_market_price` (all-in stroomprijs)
   - `sensor.buitentemperatuur` (buitentemperatuur in °C)
   - `sensor.gas_meter_gas` (cumulatieve P1-gasmeterstand in m³)
   - `sensor.gas_gebruik` (dagverbruik in m³, bijv. via een *Utility Meter* op `sensor.gas_meter_gas`)
   - `notify.mobile_app_jouw_telefoon` (de notify-service van je telefoon)
3. Gebruik je **MinderGas.nl**? Zet `mindergas_token` in `secrets.yaml` (zie [`secrets.example.yaml`](secrets.example.yaml)). Gebruik je het niet, zet dan de automatisering *MinderGas - Dagelijkse upload* uit of laat de `rest_command` weg.
4. Herstart Home Assistant (of herlaad template-entiteiten en automatiseringen).
5. Maak in Home Assistant een nieuw dashboard aan (**Instellingen → Dashboards → Dashboard toevoegen**), open de **Ruwe configuratie-editor** en plak de inhoud van [`dashboard/gas_hybride.yaml`](dashboard/gas_hybride.yaml). Vervang daarin `climate.thermostaat_binnen` en (als je Grafana gebruikt) `http://192.168.x.x:3000`.
6. **Optioneel (Grafana):** importeer [`grafana/cv-ketel-en-gasverbruik.json`](grafana/cv-ketel-en-gasverbruik.json) in Grafana via *Dashboards → New → Import* en kies je eigen InfluxDB-gegevensbron (met Home Assistant-data: `gas_meter_gas`, `buitentemperatuur`, `temperatuur_binnen_gemiddelde`, `binary_sensor.nest_stookt` en `climate.thermostaat_binnen`). Wil je het Grafana-tabblad in Home Assistant in een iframe tonen, zet dan in Grafana `GF_SECURITY_ALLOW_EMBEDDING=true` (en desgewenst anonieme leestoegang voor je lokale netwerk).
