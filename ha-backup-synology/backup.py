"""homelab-backup: exporteert HA- en Homey-config naar de homelab-repo en pusht.

Draait op de NAS (Docker), bijv. dagelijks via Synology Taakplanner.

Wat wordt geëxporteerd
- Home Assistant via de Samba-share (als HA_SMB_USER is ingevuld, aanbevolen):
    ha/*.yaml, ha/packages/, ha/blueprints/, ... = de echte config (nooit secrets.yaml)
    ha/secrets.fake.yaml = automatisch, elke !secret-naam met dummywaarde
    De API-export hieronder wordt dan overgeslagen.
- Home Assistant zonder Samba (REST + websocket API, long-lived token):
    ha/automations.yaml       - automations uit de UI (zelfde formaat als HA's eigen bestand)
    ha/scripts.yaml           - scripts uit de UI
    ha/scenes.yaml            - alleen scenes die in HA zelf gemaakt zijn (geen Hue-scènes)
    ha/yaml_automations.yaml  - automations uit YAML/packages (bijv. EMS/EMHASS), via websocket
    ha/yaml_scripts.yaml      - scripts uit YAML/packages, via websocket
- Homey Pro (lokale Web API, API-key):
    homey/flows/standard/*.json
    homey/flows/advanced/*.json
    homey/homeyscript/*.js  (optioneel; overgeslagen als de HomeyScript-API niet reageert)

Geheimen (webhook_id, token, password, api_key, ...) worden vervangen door
<REDACTED>. De backup is voor historie en review, niet om 1-op-1 terug te zetten.

Instellingen komen uit omgevingsvariabelen (zie .env.example).
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import yaml
from websocket import create_connection

REDACT_KEYS = {
    "webhook_id",
    "token",
    "access_token",
    "password",
    "api_key",
    "apikey",
    "secret",
    "client_secret",
    "pin",
    "code",  # bijv. alarm/lock codes in HA-acties
}
REDACTED = "<REDACTED>"

# Velden in Homey-flows die bij elke run veranderen en alleen ruis in git geven.
HOMEY_VOLATILE_KEYS = {"lastExecuted", "lastExecutedAt", "lastUpdated", "triggerable"}

# Mappen uit HA's /config die mee gaan bij de Samba-route.
HA_DIRS = ["packages", "blueprints", "templates", "custom_templates", "python_scripts", "themes"]
HA_KEEP = {"secrets.example.yaml", "README.md"}  # eigen bestanden in ha/ die blijven staan
HA_SKIP_FILES = {"secrets.yaml", "known_devices.yaml"}
MAX_FILE_BYTES = 1_000_000

# Regel-gebaseerd weglakken in YAML-bestanden (opmaak en !include blijven intact).
# Sleutels die op een geheim eindigen vangen ook varianten als api_password,
# refresh_token, mqtt_password en client_secret.
_SECRET_LINE = re.compile(
    r"^(?P<pre>\s*(?:-\s+)?)(?P<q>[\"']?)(?P<key>[\w-]*(?:password|passwd|token|secret|api_?key|"
    r"webhook_id|authorization)|pin|code)(?P=q)(?P<sep>\s*:\s*)(?P<val>.+?)\s*$",
    re.IGNORECASE,
)
# Inloggegevens in URL's: scheme://gebruiker:wachtwoord@host  # privacy: ok
_URL_CREDS = re.compile(r"(?P<scheme>[a-z][a-z0-9+.-]*://)[^/\s:@]+:[^/\s@]+@", re.IGNORECASE)

EXPORT_PATHS = [
    "ha",
    "ha/automations.yaml",
    "ha/scripts.yaml",
    "ha/scenes.yaml",
    "ha/yaml_automations.yaml",
    "ha/yaml_scripts.yaml",
    "homey/flows/standard",
    "homey/flows/advanced",
    "homey/homeyscript",
]


# ---------------------------------------------------------------- helpers


def env(name: str, required: bool = True, default: str | None = None) -> str | None:
    value = os.environ.get(name, default)
    if required and not value:
        sys.exit(f"Ontbrekende instelling: {name} (zie .env.example)")
    return value


def log(msg: str) -> None:
    print(f"[{dt.datetime.now().astimezone():%Y-%m-%d %H:%M:%S}] {msg}", flush=True)


def http_json(url: str, token: str, timeout: int = 30) -> Any:
    req = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def redact(obj: Any, is_homey: bool = False) -> Any:
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if is_homey and k in HOMEY_VOLATILE_KEYS:
                continue
            # 'code' alleen weglakken als het een korte string/nummer is (pincode),
            # niet bij HomeyScript-broncode of lange templates.
            if k == "code" and not (isinstance(v, (int, str)) and len(str(v)) <= 12):
                out[k] = redact(v, is_homey)
            elif k.lower() in REDACT_KEYS and isinstance(v, (str, int)):
                out[k] = REDACTED
            else:
                out[k] = redact(v, is_homey)
        return out
    if isinstance(obj, list):
        return [redact(v, is_homey) for v in obj]
    return obj


def slug(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text[:60] or "zonder-naam"


class _Dumper(yaml.SafeDumper):
    pass


def _str_repr(dumper: yaml.SafeDumper, data: str):
    style = "|" if "\n" in data else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", data, style=style)


_Dumper.add_representer(str, _str_repr)


def write_yaml(path: Path, data: Any, header: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = yaml.dump(
        data, Dumper=_Dumper, allow_unicode=True, sort_keys=False, width=1000
    )
    path.write_text(f"# {header}\n# Automatisch gegenereerd door tools/homelab-backup. Niet handmatig wijzigen.\n{body}", encoding="utf-8")


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def reset_dir(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------- Home Assistant


class HAWebsocket:
    """Minimale HA-websocketclient voor config van YAML-/package-entities.

    De REST-route /api/config/<domein>/config/<id> kent alleen automations en
    scripts uit automations.yaml/scripts.yaml (UI). De websocket-commando's
    automation/config en script/config geven de config van elke entity terug,
    ook als die in een package staat.
    """

    def __init__(self, base: str, token: str, timeout: int = 30) -> None:
        url = re.sub(r"^http", "ws", base) + "/api/websocket"
        self.ws = create_connection(url, timeout=timeout)
        self._id = 0
        if json.loads(self.ws.recv()).get("type") != "auth_required":
            raise RuntimeError("HA-websocket: onverwacht begin van handshake")
        self.ws.send(json.dumps({"type": "auth", "access_token": token}))
        reply = json.loads(self.ws.recv())
        if reply.get("type") != "auth_ok":
            raise RuntimeError(f"HA-websocket: inloggen mislukt ({reply.get('type')})")

    def call(self, msg_type: str, **data: Any) -> Any:
        self._id += 1
        self.ws.send(json.dumps({"id": self._id, "type": msg_type, **data}))
        while True:
            reply = json.loads(self.ws.recv())
            if reply.get("id") == self._id and reply.get("type") == "result":
                break
        if not reply.get("success"):
            err = reply.get("error") or {}
            raise RuntimeError(f"{err.get('code')}: {err.get('message')}")
        return reply.get("result")

    def close(self) -> None:
        try:
            self.ws.close()
        except Exception:  # noqa: BLE001, S110 - afsluiten mag nooit de backup breken
            pass


def export_ha(repo: Path) -> None:
    base = env("HA_URL").rstrip("/")
    token = env("HA_TOKEN")
    states = http_json(f"{base}/api/states", token)

    automations, scripts, scenes = [], {}, []
    yaml_automations, yaml_scripts = [], {}
    yaml_todo: list[tuple[str, str]] = []  # (entity_id, object_id) voor de websocket

    for st in states:
        eid: str = st["entity_id"]
        attrs = st.get("attributes", {})
        domain, object_id = eid.split(".", 1)
        try:
            if domain == "automation" and attrs.get("id"):
                cfg = http_json(f"{base}/api/config/automation/config/{attrs['id']}", token)
                automations.append(cfg)
            elif domain == "automation":
                yaml_todo.append((eid, object_id))  # YAML-automation zonder id
            elif domain == "script":
                cfg = http_json(f"{base}/api/config/script/config/{object_id}", token)
                scripts[object_id] = cfg
            elif domain == "scene" and attrs.get("id"):
                # Alleen in HA gemaakte scenes hebben een 'id'; Hue-scènes niet.
                cfg = http_json(f"{base}/api/config/scene/config/{attrs['id']}", token)
                scenes.append(cfg)
        except urllib.error.HTTPError as e:
            if e.code == 404 and domain in ("automation", "script"):
                # Staat niet in automations.yaml/scripts.yaml: uit YAML/package.
                yaml_todo.append((eid, object_id))
            else:
                log(f"HA: {eid} overgeslagen (HTTP {e.code})")

    if yaml_todo:
        try:
            ws = HAWebsocket(base, token)
        except Exception as e:  # noqa: BLE001
            log(f"HA: websocket niet bereikbaar, {len(yaml_todo)} YAML-entities overgeslagen ({e})")
            ws = None
        if ws:
            try:
                for eid, object_id in yaml_todo:
                    domain = eid.split(".", 1)[0]
                    try:
                        cfg = (ws.call(f"{domain}/config", entity_id=eid) or {}).get("config")
                    except RuntimeError as e:
                        log(f"HA: {eid} overgeslagen ({e})")
                        continue
                    if not cfg:
                        log(f"HA: {eid} overgeslagen (geen config)")
                    elif domain == "automation":
                        yaml_automations.append(cfg)
                    else:
                        yaml_scripts[object_id] = cfg
            finally:
                ws.close()

    def _akey(a: dict) -> str:
        return (a.get("alias") or a.get("id") or "").lower()

    automations.sort(key=_akey)
    yaml_automations.sort(key=_akey)
    scenes.sort(key=lambda s: (s.get("name") or s.get("id") or "").lower())
    scripts = dict(sorted(scripts.items()))
    yaml_scripts = dict(sorted(yaml_scripts.items()))

    write_yaml(repo / "ha/automations.yaml", redact(automations), "Home Assistant automations")
    write_yaml(repo / "ha/scripts.yaml", redact(scripts), "Home Assistant scripts")
    write_yaml(repo / "ha/scenes.yaml", redact(scenes), "Home Assistant scenes (alleen HA-eigen)")
    yaml_note = (
        "Uit YAML/packages, opgehaald via de websocket-API. Alleen ter review:"
        " !secret-waarden zijn hier al ingevuld door HA en bekende sleutels zijn weggelakt."
    )
    write_yaml(repo / "ha/yaml_automations.yaml", redact(yaml_automations), f"Home Assistant automations. {yaml_note}")
    write_yaml(repo / "ha/yaml_scripts.yaml", redact(yaml_scripts), f"Home Assistant scripts. {yaml_note}")
    log(
        f"HA: {len(automations)} automations, {len(scripts)} scripts, {len(scenes)} scenes"
        f" + YAML/packages: {len(yaml_automations)} automations, {len(yaml_scripts)} scripts"
    )


# ---------------------------------------------------------------- Home Assistant via Samba


class _LocalFS:
    """Leest uit een lokale map (handig om te testen of bij een gemounte share)."""

    def __init__(self, root: str):
        self.root = Path(root)

    def walk(self, path: Path | None = None, rel: str = ""):
        # Alleen bestanden in de hoofdmap + de mappen uit HA_DIRS; niets anders doorzoeken.
        for e in sorted(os.scandir(path or self.root), key=lambda x: x.name):
            if e.name.startswith("."):
                continue
            r = f"{rel}/{e.name}" if rel else e.name
            if e.is_dir():
                if rel or e.name in HA_DIRS:
                    yield from self.walk(Path(e.path), r)
            elif e.is_file():
                yield r, e.stat().st_size

    def read(self, rel: str) -> bytes:
        return (self.root / rel).read_bytes()


class _SmbFS:
    """Leest de HA Samba-share (add-on 'Samba share', share 'config')."""

    def __init__(self, host: str, share: str, user: str, password: str):
        import smbclient  # alleen nodig in de Samba-route

        self._smb = smbclient
        smbclient.register_session(host, username=user, password=password)  # privacy: ok
        self.base = f"\\\\{host}\\{share}"

    def walk(self, path: str | None = None, rel: str = ""):
        # Alleen bestanden in de hoofdmap + de mappen uit HA_DIRS. Zo worden
        # database, .storage, media en backups niet eens doorzocht (veel sneller).
        for e in sorted(self._smb.scandir(path or self.base), key=lambda x: x.name):
            if e.name.startswith("."):
                continue
            r = f"{rel}/{e.name}" if rel else e.name
            if e.is_dir():
                if rel or e.name in HA_DIRS:
                    yield from self.walk(f"{path or self.base}\\{e.name}", r)
            elif e.is_file():
                yield r, e.stat().st_size

    def read(self, rel: str) -> bytes:
        with self._smb.open_file(f"{self.base}\\{rel.replace('/', chr(92))}", mode="rb") as fh:
            return fh.read()


def redact_yaml_text(text: str) -> str:
    out = []
    for line in text.splitlines(keepends=True):
        m = _SECRET_LINE.match(line.rstrip("\r\n"))
        if m:
            val = m.group("val").strip()
            short_only = m.group("key").lower() in ("code", "pin")
            skip = (
                val.startswith(("!secret", "!env_var", "!include", "{{", "'{{", '"{{'))
                or val in ("", "|", ">", "|-", ">-")
                or val.strip("'\"") == REDACTED
                or (short_only and len(val.strip("'\"")) > 12)
            )
            if not skip:
                nl = "\n" if line.endswith("\n") else ""
                q = m.group("q")
                line = f"{m.group('pre')}{q}{m.group('key')}{q}{m.group('sep')}{REDACTED}{nl}"
        line = _URL_CREDS.sub(lambda u: f"{u.group('scheme')}{REDACTED}@", line)
        out.append(line)
    return "".join(out)


def _wanted(rel: str) -> bool:
    parts = rel.split("/")
    if len(parts) == 1:
        return rel.endswith((".yaml", ".yml")) and rel not in HA_SKIP_FILES
    return parts[0] in HA_DIRS and not any(p.startswith(".") for p in parts)


def export_ha_files(repo: Path, fs) -> None:
    target = repo / "ha"
    target.mkdir(exist_ok=True)
    # Vorige export opruimen (spiegelen), eigen bestanden laten staan.
    for p in target.iterdir():
        if p.name in HA_KEEP:
            continue
        if p.is_dir() and p.name in HA_DIRS + ["packages"]:
            shutil.rmtree(p)
        elif p.is_file() and p.suffix in (".yaml", ".yml"):
            p.unlink()

    secrets: set[str] = set()
    count = 0
    for rel, size in sorted(fs.walk()):
        if not _wanted(rel):
            continue
        if size > MAX_FILE_BYTES:
            log(f"HA: {rel} overgeslagen (te groot)")
            continue
        raw = fs.read(rel)
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if rel.endswith((".yaml", ".yml")):
            text = raw.decode("utf-8", errors="replace")
            # Windows-regeleindes (File editor/Samba) en ontbrekende slotregel
            # rechtzetten: HA maakt het niet uit, yamllint wel.
            text = text.replace("\r\n", "\n").replace("\r", "\n")
            if text and not text.endswith("\n"):
                text += "\n"
            secrets.update(re.findall(r"!secret\s+([\w.-]+)", text))
            dest.write_text(redact_yaml_text(text), encoding="utf-8")
        else:
            dest.write_bytes(raw)
        count += 1

    fake = "\n".join(f"{k}: dummy" for k in sorted(secrets))
    (target / "secrets.fake.yaml").write_text(
        "# Automatisch: alle !secret-namen uit de config met een dummywaarde,\n"
        "# zodat de config-check in GitHub Actions kan draaien. GEEN echte geheimen.\n"
        + (fake + "\n" if fake else ""),
        encoding="utf-8",
    )
    log(f"HA (Samba): {count} bestanden, {len(secrets)} !secret-namen")


def ha_fs():
    if os.environ.get("HA_CONFIG_DIR"):
        return _LocalFS(os.environ["HA_CONFIG_DIR"])
    if os.environ.get("HA_SMB_USER"):
        host = os.environ.get("HA_SMB_HOST") or re.sub(
            r"^https?://([^:/]+).*$", r"\1", os.environ.get("HA_URL", "")
        )
        if not host:
            sys.exit("Ontbrekende instelling: HA_SMB_HOST of HA_URL")
        log(f"HA (Samba): verbinden met \\\\{host}\\{os.environ.get('HA_SMB_SHARE', 'config')}")
        return _SmbFS(
            host,
            os.environ.get("HA_SMB_SHARE", "config"),
            env("HA_SMB_USER"),
            env("HA_SMB_PASSWORD"),
        )
    return None


# ---------------------------------------------------------------- Homey


def _flow_items(data: Any) -> list[dict]:
    if isinstance(data, dict):
        return [v for v in data.values() if isinstance(v, dict)]
    if isinstance(data, list):
        return data
    return []


def export_homey(repo: Path) -> None:
    base = env("HOMEY_URL").rstrip("/")
    key = env("HOMEY_API_KEY")

    for kind, endpoint in (("standard", "flow"), ("advanced", "advancedflow")):
        target = repo / "homey/flows" / kind
        reset_dir(target)
        flows = _flow_items(http_json(f"{base}/api/manager/flow/{endpoint}", key))
        for f in flows:
            name = f"{slug(f.get('name', ''))}__{str(f.get('id', ''))[:8]}.json"
            write_json(target / name, redact(f, is_homey=True))
        log(f"Homey: {len(flows)} {kind} flows")

    target = repo / "homey/homeyscript"
    try:
        scripts = _flow_items(http_json(f"{base}/api/app/com.athom.homeyscript/script", key))
    except (urllib.error.URLError, json.JSONDecodeError) as e:
        log(f"Homey: HomeyScripts overgeslagen ({e})")
        return
    reset_dir(target)
    for s in scripts:
        code = s.get("code")
        if not isinstance(code, str):
            continue
        name = f"{slug(s.get('name', ''))}__{str(s.get('id', ''))[:8]}.js"
        (target / name).write_text(code if code.endswith("\n") else code + "\n", encoding="utf-8")
    log(f"Homey: {len(scripts)} HomeyScripts")


# ---------------------------------------------------------------- git


def git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=check, capture_output=True, text=True
    )


def prepare_repo(repo: Path) -> None:
    owner_repo = env("GITHUB_REPO")
    pat = env("GITHUB_TOKEN")
    branch = env("GITHUB_BRANCH", required=False, default="main")
    url = f"https://x-access-token:{pat}@github.com/{owner_repo}.git"

    if not (repo / ".git").exists():
        repo.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["git", "clone", "--depth", "50", "--branch", branch, url, str(repo)],
            check=True, capture_output=True, text=True,
        )
    else:
        git(repo, "remote", "set-url", "origin", url)
        git(repo, "fetch", "--depth", "50", "origin", branch)
        git(repo, "reset", "--hard", f"origin/{branch}")
    git(repo, "config", "user.name", "homelab-backup")
    git(repo, "config", "user.email", "homelab-backup@users.noreply.github.com")


def commit_and_push(repo: Path) -> None:
    branch = env("GITHUB_BRANCH", required=False, default="main")
    existing = [p for p in EXPORT_PATHS if (repo / p).exists()]
    git(repo, "add", "-A", "--", *existing)
    if git(repo, "diff", "--cached", "--quiet", check=False).returncode == 0:
        log("Geen wijzigingen.")
        return
    stat = git(repo, "diff", "--cached", "--stat").stdout.strip().splitlines()
    msg = f"backup: {dt.datetime.now().astimezone():%Y-%m-%d} ({stat[-1].strip() if stat else 'wijzigingen'})"
    git(repo, "commit", "-m", msg)
    if os.environ.get("DRY_RUN") == "1":
        log(f"DRY_RUN: commit gemaakt, niet gepusht: {msg}")
        return
    # Pushte iets anders (Homey-backup, een codewijziging) tussendoor? Dan eerst
    # bijwerken en opnieuw proberen; de backup raakt alleen eigen bestanden.
    for attempt in range(1, 4):
        result = git(repo, "push", "origin", f"HEAD:{branch}", check=False)
        if result.returncode == 0:
            log(f"Gepusht: {msg}")
            return
        log(f"Push geweigerd (poging {attempt}), bijwerken en opnieuw proberen")
        git(repo, "pull", "--rebase", "--depth", "50", "origin", branch)
    raise subprocess.CalledProcessError(result.returncode, "git push", stderr=result.stderr)


# ---------------------------------------------------------------- main


def main() -> int:
    repo = Path(env("REPO_DIR", required=False, default="/repo"))
    try:
        if os.environ.get("SKIP_GIT") != "1":
            prepare_repo(repo)
        fs = ha_fs()
        if fs is not None:
            # Samba: de echte config-bestanden (incl. packages); API-export niet nodig.
            export_ha_files(repo, fs)
        elif os.environ.get("HA_URL"):
            export_ha(repo)
        if os.environ.get("HOMEY_URL"):
            export_homey(repo)
        if os.environ.get("SKIP_GIT") != "1":
            commit_and_push(repo)
    except subprocess.CalledProcessError as e:
        # stderr kan de token-URL bevatten: maskeren.
        err = re.sub(r"x-access-token:[^@]+@", "x-access-token:***@", e.stderr or "")
        log(f"git-fout: {err.strip()}")
        return 1
    except urllib.error.URLError as e:
        log(f"Verbindingsfout: {e}")
        return 1
    except Exception as e:  # noqa: BLE001 - o.a. Samba-fouten, melden zonder wachtwoord
        log(f"Fout: {type(e).__name__}: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
