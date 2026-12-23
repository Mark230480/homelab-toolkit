# homelab-toolkit

Scripts en kennis uit mijn eigen slimme huis, opgeschoond zodat jij ze kunt gebruiken. Alles draait bij mij dagelijks op Home Assistant, een Homey Pro (2019) en een Synology NAS.

*English summary below.*

## Wat zit erin

| Map | Wat het doet | Voor wie |
|---|---|---|
| [`homey-backup-homeyscript/`](homey-backup-homeyscript/) | Zet elke nacht al je Homey-flows als JSON in GitHub, met versiegeschiedenis. **Werkt ook op de Homey Pro (Early 2019)**, die geen API-sleutels heeft. | Homey-gebruikers |
| [`ha-backup-synology/`](ha-backup-synology/) | Backupcontainer voor een Synology NAS: zet je Home Assistant-config (incl. packages) elke nacht in GitHub. Wachtwoorden en webhooks worden weggelakt. | HA + Synology |
| [`ems-emhass-thuisbatterij/`](ems-emhass-thuisbatterij/) | Een compleet energiemanagementsysteem in HA voor een thuisbatterij: EMHASS plant op basis van dynamische stroomprijzen en zonprognose, HA voert uit, met veiligheden en bewaking. | Thuisbatterij + dynamisch contract |
| [`ems-dashboard/`](ems-dashboard/) | Dashboard voor dat EMS: batterij nu, het plan voor de komende uren, stroomprijs per uur en de besparing in euro's (zon en batterij apart). Gebaseerd op het werk van maxxie85. | Gebruikers van het EMS |
| [`gas-hybride-dashboard/`](gas-hybride-dashboard/) | Dashboard, HA-package en Grafana-dashboard voor hybride verwarmen (airco vs CV-ketel): live break-even warmteprijs, gaskosten en nachtelijke MinderGas.nl-upload. | Airco + CV-ketel / dynamisch contract |
| [`blueprints/`](blueprints/) | 10 blueprints: deurbel (licht en geluid), slimme kachel op stroomprijs, deur automatisch op slot, avondcheck, batterij, melding bij dure stroom, klimaat-schema, licht bij beweging. Importeren met één klik. | Iedereen met HA |
| [`garmin-grafana-export/`](garmin-grafana-export/) | Garmin-gezondheids- en trainingsdata in InfluxDB + Grafana op de NAS, met een dagelijkse CSV-export en mail. | Sporters met een Garmin |

## Privacy

Deze repo bevat geen wachtwoorden, tokens, IP-adressen, namen of kamers. Elke wijziging gaat door een automatische [privacy-scan](tools/privacy_scan.py) (zie het tabblad **Actions**). Wil je zelf iets bijdragen? Draai eerst:

```bash
python3 tools/privacy_scan.py
```

## Automatische controles

Bij elke wijziging draait GitHub Actions:
- **privacy**: zoekt in de bestanden én in de hele git-geschiedenis naar IP-adressen, e-mailadressen, tokens, webhooks, wachtwoorden en integratie-ID's;
- **lint**: Python (ruff) en YAML (yamllint);
- **ha-config-check**: start een echte Home Assistant met de EMS- en dashboard-packages en alle 10 blueprints en controleert of de config geldig is.

## Meedoen

Verbetering of vraag? Open een **Issue**, of stel een wijziging voor met een **Pull request**. Pas je iets aan voor je eigen situatie, maak dan een **Fork** (je eigen kopie).

## Licentie

[MIT](LICENSE): gebruik, aanpassen en delen mag, ook commercieel. Geen garantie: vooral bij het aansturen van een thuisbatterij ben je zelf verantwoordelijk voor wat je instelt.

---

## English summary

Practical scripts from a real smart home (Home Assistant, Homey Pro 2019, Synology NAS), cleaned of all personal data:

- **Homey flow backup via HomeyScript**: nightly backup of all Homey flows to GitHub. Works on the Homey Pro (Early 2019), which has no API keys.
- **Home Assistant backup container for Synology**: nightly config backup to GitHub via Samba, with secrets redacted.
- **Home battery EMS with EMHASS**: price- and solar-forecast-driven battery control with safety interlocks and monitoring (Dutch comments).
- **EMS dashboard**: battery status, the EMHASS plan chart, hourly prices and savings in euros (solar and battery separately). Based on the work of maxxie85.
- **Gas & Hybrid heating dashboard**: Home Assistant package, Sections dashboard and Grafana dashboard comparing AC vs gas boiler heat cost per kWh, daily gas cost and nightly MinderGas.nl upload.
- **10 blueprints**: doorbell light/sound, price-aware heater, auto-lock, night check, low battery, expensive-power warning, climate schedule, motion fade-out, temporary full light with state restore.
- **Garmin → InfluxDB → Grafana** with daily CSV export and e-mail.

Documentation is mainly in Dutch. Issues and pull requests in English are welcome.
