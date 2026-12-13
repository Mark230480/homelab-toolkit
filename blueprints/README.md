# Blueprints

Tien blueprints uit een echt huis, met Home Assistant en Homey. Allemaal getest: bij elke wijziging laadt GitHub Actions ze in een echte Home Assistant.

**Importeren:** klik op de knop **Importeer**. Of ga in Home Assistant naar Instellingen → Automatiseringen → Blueprints → *Blueprint importeren*, en plak de link uit de tabel.

| Blueprint | Wat het doet | Importeren |
|---|---|---|
| **Lamp tijdelijk vol aan** | Deur open of thuiskomst → lamp een paar minuten op 100%, daarna precies terug naar de vorige stand | [Importeer][b1] |
| **Deurbel: lampen in een kleur** | Bij aanbellen kleuren lampen een paar seconden rood (of een andere kleur), daarna terug naar de vorige stand. Handig als je de bel niet hoort | [Importeer][b2] |
| **Deurbel: geluid op speakers** | Belgeluid een paar keer op Google Nest of Sonos, op een vast volume. Daarna krijgt elke speaker zijn eigen volume terug | [Importeer][b3] |
| **Slimme kachel op stroomprijs** | Kachel aan als het koud is **én** de stroom goedkoop, uit bij de doeltemperatuur of na een maximale tijd | [Importeer][b4] |
| **Deur automatisch op slot** | 's Avonds op slot zodra de deur een paar minuten dicht is, plus een vast vangnet-moment | [Importeer][b5] |
| **Avondcheck deuren** | Op een vast tijdstip één melding met precies welke deur open of van het slot is | [Importeer][b6] |
| **Batterij bijna leeg** | Melding als een slot, sensor of afstandsbediening onder een grens zakt | [Importeer][b7] |
| **Melding: dure stroom** | Waarschuwing als airco, kachel of droger aan staat terwijl de stroomprijs hoog is | [Importeer][b8] |
| **Klimaat-schema** | Airco of warmtepomp op vaste dagen en tijden aan, met stand en temperatuur, en weer uit | [Importeer][b9] |
| **Beweging: licht uitfaden** | Bij beweging licht vol aan, daarna heel langzaam uitdoven. Geen harde klik uit | [Importeer][b10] |

## Goed om te weten

- **"Terug naar de vorige stand"** werkt met een momentopname (`scene.create` met `snapshot_entities`). Lampen gaan terug naar precies dezelfde kleur, helderheid of uit.
- **Meldingen:** vul bij *Meldingsdienst* de notify-actie van je telefoon in, bijvoorbeeld `notify.mobile_app_jouw_telefoon`. Je vindt hem in Ontwikkelaarstools → Acties, zoek op `notify.`.
- **Stroomprijs:** de energie-blueprints verwachten een sensor met de prijs in **euro per kWh**, bijvoorbeeld van EnergyZero, Tibber, Frank Energie of Nord Pool.
- **Werkdag en weekend:** gebruik het klimaat-schema twee keer, met andere dagen en tijden.

[b1]: https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FMark230480%2Fhomelab-toolkit%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fhomelab-toolkit%2Flamp_tijdelijk_vol.yaml
[b2]: https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FMark230480%2Fhomelab-toolkit%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fhomelab-toolkit%2Fdeurbel_lampen_kleur.yaml
[b3]: https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FMark230480%2Fhomelab-toolkit%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fhomelab-toolkit%2Fdeurbel_geluid_speakers.yaml
[b4]: https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FMark230480%2Fhomelab-toolkit%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fhomelab-toolkit%2Fslimme_kachel_stroomprijs.yaml
[b5]: https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FMark230480%2Fhomelab-toolkit%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fhomelab-toolkit%2Fdeur_auto_op_slot.yaml
[b6]: https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FMark230480%2Fhomelab-toolkit%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fhomelab-toolkit%2Favondcheck_deuren.yaml
[b7]: https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FMark230480%2Fhomelab-toolkit%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fhomelab-toolkit%2Fbatterij_bijna_leeg.yaml
[b8]: https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FMark230480%2Fhomelab-toolkit%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fhomelab-toolkit%2Fdure_stroom_melding.yaml
[b9]: https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FMark230480%2Fhomelab-toolkit%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fhomelab-toolkit%2Fklimaat_schema.yaml
[b10]: https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FMark230480%2Fhomelab-toolkit%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fhomelab-toolkit%2Fbeweging_licht_uitfaden.yaml
