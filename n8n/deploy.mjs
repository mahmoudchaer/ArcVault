// Build the workflow and deploy it to the running n8n container, keeping
// settings made in the editor that the builder cannot know about (the Gmail
// trigger's OAuth credential and enabled state; its filter comes from config).
//
//   node n8n/deploy.mjs
//
// Steps: build -> export live workflow -> copy live Gmail node into the build
// -> import -> publish -> recreate the container (also reloads .env).

import { execSync } from 'node:child_process';
import { readFileSync, writeFileSync, existsSync, rmSync, mkdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const root = new URL('../', import.meta.url);
const path = (p) => fileURLToPath(new URL(p, root));
const sh = (cmd) => execSync(cmd, { cwd: path('.'), stdio: ['ignore', 'pipe', 'pipe'] }).toString();
const ID = 'ArcVaultTriage01';
const LIVE = '.n8n-io/live_export.json';
const MERGED = '.n8n-io/deploy_workflow.json';

mkdirSync(path('.n8n-io'), { recursive: true });
sh('node n8n/build.mjs');
const built = JSON.parse(readFileSync(path('n8n/workflow.json'), 'utf8'));
const config = JSON.parse(readFileSync(path('config.json'), 'utf8'));

let kept = 'none (no live workflow yet)';
try {
  sh(`docker exec arcvault-n8n n8n export:workflow --id=${ID} --output=/files/io/live_export.json`);
  let live = JSON.parse(readFileSync(path(LIVE), 'utf8'));
  live = Array.isArray(live) ? live[0] : live;
  const keptParts = [];
  // Gmail trigger: keep the live credential and enabled state; filters come from
  // config (gmail.intake_address). Without an address it is forced off, so the
  // whole inbox is never sent to the LLM.
  const liveGmail = live.nodes.find((n) => n.type === 'n8n-nodes-base.gmailTrigger');
  const i = built.nodes.findIndex((n) => n.type === 'n8n-nodes-base.gmailTrigger');
  if (liveGmail && i >= 0) {
    const hasAddress = Boolean(config.gmail?.intake_address);
    if (liveGmail.credentials) built.nodes[i].credentials = liveGmail.credentials;
    built.nodes[i].disabled = !hasAddress || Boolean(liveGmail.disabled);
    if (!hasAddress && !liveGmail.disabled) console.warn('gmail.intake_address is empty in config: Gmail trigger disabled.');
    keptParts.push(`Gmail node (credential: ${liveGmail.credentials ? 'yes' : 'no'}, enabled: ${!built.nodes[i].disabled}, filter: ${built.nodes[i].parameters.filters.q})`);
  }
  // Any other node: keep only the credential selected in the editor (e.g. Google Sheets).
  for (const node of built.nodes) {
    if (node.type === 'n8n-nodes-base.gmailTrigger') continue;
    // Same name, or (after a rename) the only node of that type on both sides.
    const sameType = (list) => list.filter((n) => n.type === node.type);
    const twin = live.nodes.find((n) => n.name === node.name && n.type === node.type)
      || (sameType(live.nodes).length === 1 && sameType(built.nodes).length === 1 ? sameType(live.nodes)[0] : null);
    if (twin && twin.credentials) {
      node.credentials = twin.credentials;
      keptParts.push(`${node.name} credential`);
    }
  }
  kept = keptParts.join(', ') || 'nothing to keep';
} catch (e) {
  // Never overwrite the live workflow without having read it: that would wipe credentials.
  if (!process.argv.includes('--fresh')) {
    console.error('Could not export the live workflow, so its credentials cannot be preserved. Nothing was deployed.');
    console.error('First deploy on a new instance? Re-run with --fresh.\n' + String(e.stderr || e.message).slice(0, 500));
    process.exit(1);
  }
}

writeFileSync(path(MERGED), JSON.stringify(built, null, 2));
sh(`docker exec arcvault-n8n n8n import:workflow --input=/files/io/deploy_workflow.json`);
try {
  sh(`docker exec arcvault-n8n n8n publish:workflow --id=${ID}`);
} catch (e) {
  const out = String(e.stdout || '') + String(e.stderr || '');
  const reason = out.split('\n').filter((l) => !l.startsWith('[license')).join('\n').trim();
  console.error(`Imported as a draft, but n8n refused to publish it:\n${reason}\n`
    + 'Fix it in the editor (usually: select the credential on the node named above), then re-run this script.');
  process.exit(1);
}
sh('docker compose up -d --force-recreate');
for (const f of [LIVE, MERGED]) if (existsSync(path(f))) rmSync(path(f));

// Wait for n8n to come back. Node's fetch and timers, not curl/sleep, so this runs on Windows too.
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
let up = false;
for (let t = 0; t < 30 && !up; t++) {
  try { up = (await (await fetch('http://localhost:5678/healthz')).text()).includes('ok'); } catch (e) { /* not up yet */ }
  if (!up) await wait(2000);
}
if (!up) console.warn('n8n did not report healthy within 60 s; check `docker compose logs n8n`.');
await wait(3000);
console.log(`Deployed ${built.meta.prompt_version}. Preserved from live: ${kept}.`);
