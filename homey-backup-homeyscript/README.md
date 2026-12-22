# Homey-flows elke nacht naar GitHub (via HomeyScript)

Homey heeft geen versiebeheer voor flows. Pas je een flow aan en gaat er iets mis, dan weet je niet meer hoe hij was. Dit script zet elke nacht al je flows als JSON in een GitHub-repo. Elke wijziging wordt een commit, zodat je per dag precies ziet wat er veranderd is.

**Waarom via HomeyScript?** De Homey Pro (Early 2019) heeft geen API-sleutels, dus een NAS of server kan hem niet uitlezen. Dit script draait op de Homey zelf en stuurt de flows naar GitHub. Het werkt ook op nieuwere Homeys.

## Wat het doet

- Haalt alle standard- en advanced flows op (`Homey.flow.getFlows()` / `getAdvancedFlows()`).
- Exporteert (met `INCLUDE_INVENTORY = true`) ook je apparaten, zones, logica-variabelen, apps en flow-mappen zonder live sensorwaarden of variabele-inhoud — zodat er geen ruis-commits ontstaan en je toch alle ID's en capabilities hebt.
- Lakt geheimen weg (`webhook_id`, `token`, `password`, `api_key`, ...) en laat velden weg die elke run veranderen.
- Maakt **één commit** via de GitHub API (Git Data API). Geen wijzigingen betekent geen commit.
- Flows die je op de Homey verwijdert, verdwijnen ook uit de repo.

Resultaat in je repo:
```
homey/flows/standard/<naam>__<id>.json
homey/flows/advanced/<naam>__<id>.json
homey/inventory/devices.json
homey/inventory/zones.json
homey/inventory/variables.json
homey/inventory/apps.json
homey/inventory/folders.json
```

## Installatie (±10 minuten)

### 1. GitHub-repo en token
1. Maak een **privé** repo aan, bijvoorbeeld `homey-backup`.
2. Maak een token: GitHub → Settings → Developer settings → **Fine-grained tokens** → Generate new token
   - Repository access: **Only select repositories** → jouw repo
   - Permissions → **Contents: Read and write**

### 2. Token opslaan in Homey (eenmalig)
1. Installeer de app **HomeyScript** en open hem op [my.homey.app](https://my.homey.app).
2. Nieuw script `homelab-setup-token` → plak [`homelab-setup-token.js`](homelab-setup-token.js).
3. Zet je token tussen de aanhalingstekens: `const TOKEN = 'github_pat_...';`
4. Klik **Test**. Als het goed is zie je *Token opgeslagen*.
5. Zet de regel terug naar `''` en sla op. Het token blijft bewaard in HomeyScript (`global.set`) en staat nergens als tekst.

### 3. Backupscript
1. Nieuw script `homelab-backup-flows` → plak [`homelab-backup-flows.js`](homelab-backup-flows.js).
2. Pas bovenaan `REPO` aan: `const REPO = 'jouw-gebruiker/jouw-repo';`
3. Klik **Test**. Als het goed is zie je *Gepusht: abc1234 (32 flows, 0 verwijderd)*.

### 4. Elke nacht
Maak een flow: **Als** *De tijd is 03:30* → **Dan** *HomeyScript: voer een script uit* → `homelab-backup-flows`.

## Problemen

| Melding | Oplossing |
|---|---|
| `Geen GITHUB_TOKEN` | Stap 2 opnieuw |
| `HTTP 401` | Token verkeerd of verlopen |
| `HTTP 403` / `404` | Token mist *Contents: Read and write* op de repo, of `REPO` klopt niet |
| `HTTP 409` / `422` | Een andere backup pushte tegelijk; tijden uit elkaar zetten en opnieuw proberen |
| `ReferenceError: github_pat is not defined` | Aanhalingstekens vergeten rond het token in stap 2 |

---

**English:** HomeyScript that backs up all Homey flows to a GitHub repo every night, one commit per change. Works on the Homey Pro (Early 2019), which has no API keys. Store a fine-grained GitHub token once with `homelab-setup-token.js`, set `REPO` in `homelab-backup-flows.js`, and run it from a daily flow.
