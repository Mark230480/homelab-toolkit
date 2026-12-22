// homelab-backup-flows: zet alle Homey-flows als JSON in GitHub (repo homelab).
//
// Draait als HomeyScript op de Homey zelf, dus er is geen API-sleutel nodig
// (werkt ook op Homey Pro Early 2019). Plan het in met een flow:
//   Als: "De tijd is 03:00"  ->  Dan: HomeyScript "Voer homelab-backup-flows uit"
//
// Het GitHub-token staat NIET in dit script maar in een HomeyScript-global,
// eenmalig gezet met homelab-setup-token.js. Zo kan dit script veilig in git.
//
// Resultaat: één commit per run met wijzigingen in
//   homey/flows/standard/<naam>__<id8>.json
//   homey/flows/advanced/<naam>__<id8>.json
//   homey/inventory/{devices,zones,variables,apps,folders}.json  (als INCLUDE_INVENTORY = true)
// Geen wijzigingen = geen commit.

const REPO = 'JOUW-GEBRUIKER/JOUW-REPO';
const BRANCH = 'main';
const INCLUDE_INVENTORY = true;
const API = `https://api.github.com/repos/${REPO}`;

const REDACT_KEYS = ['webhook_id', 'token', 'access_token', 'password', 'api_key', 'apikey', 'secret', 'client_secret', 'pin'];
const VOLATILE_KEYS = ['lastExecuted', 'lastExecutedAt', 'lastUpdated', 'triggerable'];

const token = global.get('GITHUB_TOKEN');
if (!token) throw new Error('Geen GITHUB_TOKEN. Draai eerst homelab-setup-token.js');

// ---------------------------------------------------------------- helpers

async function gh(method, path, body) {
  const res = await fetch(`${API}${path}`, {
    method,
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: 'application/vnd.github+json',
      'X-GitHub-Api-Version': '2022-11-28',
      'Content-Type': 'application/json',
      'User-Agent': 'homey-homelab-backup',
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`GitHub ${method} ${path}: HTTP ${res.status} ${text.slice(0, 200)}`);
  }
  return res.json();
}

function clean(obj) {
  if (Array.isArray(obj)) return obj.map(clean);
  if (obj && typeof obj === 'object') {
    const out = {};
    for (const key of Object.keys(obj).sort()) {
      if (VOLATILE_KEYS.includes(key)) continue;
      const v = obj[key];
      if (REDACT_KEYS.includes(key.toLowerCase()) && (typeof v === 'string' || typeof v === 'number')) {
        out[key] = '<REDACTED>';
      } else {
        out[key] = clean(v);
      }
    }
    return out;
  }
  return obj;
}

function slug(text) {
  const s = String(text || '')
    .toLowerCase()
    .normalize('NFKD').replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 60);
  return s || 'zonder-naam';
}

function filesFor(kind, flows) {
  return Object.values(flows).map((f) => ({
    path: `homey/flows/${kind}/${slug(f.name)}__${String(f.id).slice(0, 8)}.json`,
    content: JSON.stringify(clean(f), null, 2) + '\n',
  }));
}

function byId(a, b) {
  return String(a.id || '').localeCompare(String(b.id || ''));
}

function pick(obj, keys) {
  const out = {};
  for (const k of keys) {
    if (obj && obj[k] !== undefined) out[k] = obj[k];
  }
  return out;
}

function summarizeDevice(d) {
  const caps = {};
  const srcCaps = d.capabilitiesObj || {};
  for (const capId of Object.keys(srcCaps).sort()) {
    // Live waarde & lastUpdated weglaten zodat sensoren geen dagelijkse diffs geven
    caps[capId] = pick(srcCaps[capId], ['id', 'title', 'type', 'getable', 'setable', 'units', 'min', 'max', 'step', 'values']);
  }
  return clean({
    ...pick(d, ['id', 'name', 'zone', 'class', 'driverId', 'driverUri', 'capabilities']),
    capabilitiesObj: caps,
  });
}

async function inventoryFiles() {
  const [devices, zones, variables, apps, folders] = await Promise.all([
    Homey.devices.getDevices().catch(() => ({})),
    Homey.zones.getZones().catch(() => ({})),
    Homey.logic.getVariables().catch(() => ({})),
    Homey.apps.getApps().catch(() => ({})),
    Homey.flow.getFlowFolders().catch(() => ({})),
  ]);

  const items = [
    ['devices', Object.values(devices).map(summarizeDevice).sort(byId)],
    ['zones', Object.values(zones).map((z) => clean(pick(z, ['id', 'name', 'parent', 'icon']))).sort(byId)],
    // Variabele-waarden weglaten (voorkomt ruis én voorkomt dat eventuele geheimen in tekstvariabelen lekken)
    ['variables', Object.values(variables).map((v) => clean(pick(v, ['id', 'name', 'type']))).sort(byId)],
    ['apps', Object.values(apps).map((a) => clean(pick(a, ['id', 'name', 'version', 'enabled', 'ready', 'channel']))).sort(byId)],
    ['folders', Object.values(folders).map((f) => clean(pick(f, ['id', 'name', 'parent']))).sort(byId)],
  ];

  return items.map(([name, data]) => ({
    path: `homey/inventory/${name}.json`,
    content: JSON.stringify(data, null, 2) + '\n',
  }));
}

// ---------------------------------------------------------------- export

const standard = await Homey.flow.getFlows();
const advanced = await Homey.flow.getAdvancedFlows();
const flowFiles = [...filesFor('standard', standard), ...filesFor('advanced', advanced)];
const invFiles = INCLUDE_INVENTORY ? await inventoryFiles() : [];
const files = [...flowFiles, ...invFiles];
const wanted = new Set(files.map((f) => f.path));

// Huidige stand van de repo
const ref = await gh('GET', `/git/ref/heads/${BRANCH}`);
const headSha = ref.object.sha;
const head = await gh('GET', `/git/commits/${headSha}`);
const baseTree = await gh('GET', `/git/trees/${head.tree.sha}?recursive=1`);

// Bestanden die op Homey verwijderd zijn, ook uit de repo halen
const deletions = baseTree.tree
  .filter((e) => e.type === 'blob' && /^homey\/(flows\/(standard|advanced)|inventory)\/.+\.json$/.test(e.path))
  .filter((e) => !wanted.has(e.path))
  .map((e) => ({ path: e.path, mode: '100644', type: 'blob', sha: null }));

const tree = await gh('POST', '/git/trees', {
  base_tree: head.tree.sha,
  tree: [
    ...files.map((f) => ({ path: f.path, mode: '100644', type: 'blob', content: f.content })),
    ...deletions,
  ],
});

if (tree.sha === head.tree.sha) {
  log(`Geen wijzigingen (${flowFiles.length} flows, ${invFiles.length} inventory-bestanden).`);
  return 'geen wijzigingen';
}

const date = new Date().toLocaleDateString('sv-SE', { timeZone: 'Europe/Amsterdam' });
const commit = await gh('POST', '/git/commits', {
  message: `backup homey: ${date} (${flowFiles.length} flows, ${invFiles.length} inventory, ${deletions.length} verwijderd)`,
  tree: tree.sha,
  parents: [headSha],
  author: { name: 'homey-backup', email: 'homey-backup@users.noreply.github.com', date: new Date().toISOString() },
});
await gh('PATCH', `/git/refs/heads/${BRANCH}`, { sha: commit.sha });

log(`Gepusht: ${commit.sha.slice(0, 7)} (${flowFiles.length} flows, ${invFiles.length} inventory, ${deletions.length} verwijderd)`);
return commit.sha.slice(0, 7);
