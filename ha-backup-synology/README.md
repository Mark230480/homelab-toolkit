# Home Assistant-config elke nacht naar GitHub (Synology)

Een kleine Docker-container op je Synology NAS die elke nacht je Home Assistant-configuratie in een GitHub-repo zet. Elke wijziging wordt een commit met diff, en GitHub Actions kan controleren of je config geldig is.

## Wat het meeneemt

**Via de Samba-share (aanbevolen):** je echte bestanden, zoals ze op HA staan:
- `configuration.yaml`, `automations.yaml`, `scripts.yaml` en andere `.yaml` in de hoofdmap
- de mappen `packages/`, `blueprints/`, `templates/`, `custom_templates/`, `python_scripts/`, `themes/`
- automatisch een `secrets.fake.yaml` met een dummywaarde voor elke `!secret`, zodat een config-check in GitHub Actions kan draaien

**Nooit:** `secrets.yaml`, `.storage/`, de database, logs, backups, `custom_components/`.

**Zonder Samba:** alleen via de API: automations en scripts als YAML.

**Weggelakt** (wordt `<REDACTED>`): `webhook_id`, alles wat eindigt op `password`, `token`, `secret` of `api_key`, `authorization`, pincodes en `gebruiker:wachtwoord@` in URL's.

## Bestanden

| Bestand | Doel |
|---|---|
| `backup.py` | Het programma |
| `Dockerfile` / `docker-compose.yml` | De container |
| `backup.env.example` | Sjabloon voor je instellingen. Kopieer naar `backup.env` |
| `taakplanner.sh` | Wat de Synology Taakplanner elke nacht draait |

## Installatie

1. **Sleutels maken**
   - GitHub: fine-grained token, alleen jouw backup-repo, **Contents: Read and write**.
   - Home Assistant: profiel → Beveiliging → **Langdurige toegangstokens**.
   - Samba: de gebruikersnaam en het wachtwoord uit de add-on **Samba share**. Tip: zet bij `allow_hosts` alleen het IP van je NAS.
2. **Map op de NAS:** `docker/homelab-backup/` met deze bestanden en een **lege** submap `repo/`.
3. **`backup.env`:** kopieer `backup.env.example` en vul in. Gebruik IP-adressen, geen `.local`-namen.
4. **Container Manager** → Project → Maken → pad `docker/homelab-backup` → bestaande `docker-compose.yml`.
5. **Taakplanner** → Geplande taak → Door gebruiker gedefinieerd script, gebruiker `root`, dagelijks 03:15:
   ```
   /bin/sh /volume1/docker/homelab-backup/taakplanner.sh
   ```
6. **Test:** in de Taakplanner de taak aanklikken → **Uitvoeren** → kijk in `backup.log`.

## Lessen uit de praktijk

- **`network_mode: host`**: anders kan de container `github.com` soms niet vinden als je DNS (Pi-hole/AdGuard) op dezelfde NAS draait.
- **`safe.directory`**: de map `repo` is van een NAS-gebruiker, git draait als root. Zonder deze instelling weigert git.
- **Windows-regeleinden:** HA-bestanden die op Windows bewerkt zijn, hebben vaak CRLF. Het script zet ze om naar `\n`, anders faalt yamllint.
- **Geweigerde push:** pushte iets anders tussendoor (bijvoorbeeld de Homey-backup), dan werkt het script eerst bij en probeert het tot 3 keer opnieuw.
- **Samba-snelheid:** het script doorzoekt alleen de hoofdmap en de mappen die het nodig heeft, niet de database of media.
- **Eén taak:** zet de backup maar in één Taakplanner-taak, anders draait hij twee keer.
