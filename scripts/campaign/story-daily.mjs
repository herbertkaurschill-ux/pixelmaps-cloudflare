#!/usr/bin/env node
// Taegliche Story-Routine: veroeffentlicht jeden Tag um 14:00 (Europe/Berlin)
// genau ein 15-Sekunden-Story-Video. Die Sprache rotiert ueber alle 12
// Sprachen, damit keine Sprache bevorzugt wird.
//
//   node scripts/campaign/story-daily.mjs            # heute 14:00 einplanen
//   node scripts/campaign/story-daily.mjs --dry      # nur zeigen
//   node scripts/campaign/story-daily.mjs --lang en  # Sprache erzwingen
//   node scripts/campaign/story-daily.mjs --force    # trotz State erneut
//
// Idempotent: pro Tag und Kanal wird hoechstens einmal geplant (State-Datei).
// Ein Lock verhindert Doppel-Posts, falls Launchd und ein manueller Lauf
// gleichzeitig starten. Buffer-Free-Limit (max. 10 scheduled/Kanal) wird
// eingehalten, weil pro Kanal nur ein Post pro Tag dazukommt.
process.env.TZ = process.env.TZ || "Europe/Berlin";

import fs from "fs";
import os from "os";
import path from "path";
import { fileURLToPath } from "url";
import { createRequire } from "module";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);
const { buildPost, STORY_TITLES } = require("./post-text.cjs");

const CFG = JSON.parse(fs.readFileSync(path.join(os.homedir(), ".n8n/agent/config.json"), "utf8"));
const ORG = CFG.bufferOrgId || "6aafe8c03cf501260e7e406c";
const CH = CFG.bufferChannels || {};
const TOKEN = CFG.bufferAccessToken;
const STATE_FILE = path.join(HERE, ".story-daily-state.json");
const LOCK_FILE = path.join(HERE, ".story-daily.lock");
const DRY = process.argv.includes("--dry");
const FORCE = process.argv.includes("--force");
const NOW_MODE = process.argv.includes("--now");
const arg = (name, fallback) => {
  const i = process.argv.indexOf(name);
  return i > -1 ? process.argv[i + 1] : fallback;
};

const PLATFORMS = ["YouTubeShorts", "TikTok", "Instagram"];
const LANGS = ["de", "en", "fr", "es", "it", "nl", "pl", "pt", "tr", "ru", "zh", "hi"];
// Anker: 11.12.2026 = Deutsch. Danach taeglich die naechste Sprache.
const ANCHOR = Date.parse("2026-12-11T00:00:00Z") / 86400000;

const TITLES = STORY_TITLES;

const pad = (n) => String(n).padStart(2, "0");
const todayLocal = () => {
  const d = new Date();
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
};
const dayIndex = (date) => Math.floor(Date.parse(date + "T00:00:00Z") / 86400000);
const langFor = (date) => LANGS[(((dayIndex(date) - ANCHOR) % LANGS.length) + LANGS.length) % LANGS.length];

function dueAtFor(date) {
  const [y, m, d] = date.split("-").map(Number);
  let due = new Date(y, m - 1, d, 14, 0, 0, 0); // 14:00 Ortszeit (Europe/Berlin)
  if (NOW_MODE || due.getTime() < Date.now() + 60000) {
    // Nach 14:00 oder manuell: in ~2 Minuten, damit Buffer nicht in der
    // Vergangenheit plant.
    due = new Date(Date.now() + 2 * 60000);
  }
  return due.toISOString();
}

const H = { Authorization: "Bearer " + TOKEN, "Content-Type": "application/json" };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

let _rl = 0;
async function gql(query, vars) {
  const r = await fetch("https://api.buffer.com", {
    method: "POST", headers: H, body: JSON.stringify({ query, variables: vars }),
  });
  const txt = await r.text();
  let j;
  try { j = JSON.parse(txt); } catch (_) { j = { raw: txt }; }
  if (j.errors && j.errors.length) {
    if ((j.errors[0].extensions || {}).code === "RATE_LIMIT_EXCEEDED") {
      _rl++;
      const wait = Math.min(120 * _rl * 1000, 10 * 60 * 1000);
      console.log(`    Rate-Limit (#${_rl}): warte ${Math.round(wait / 1000)}s ...`);
      await sleep(wait);
      return gql(query, vars);
    }
    throw new Error(j.errors[0].message + " · " + txt.slice(0, 160));
  }
  _rl = 0;
  return j;
}

const ROWS_Q = `query($o:OrganizationId!,$f:PostsFiltersInput!){posts(input:{organizationId:$o,filter:$f,sort:[{field:dueAt,direction:asc}]}){edges{node{id status dueAt}}}}`;

async function scheduledRows(channelId) {
  const now = Date.now();
  const out = [];
  for (let t = now - 864e5; t < now + 20 * 864e5; t += 4 * 864e5) {
    const e = Math.min(t + 4 * 864e5, now + 20 * 864e5);
    const f = {
      channelIds: [channelId], status: ["scheduled"],
      dueAt: { start: new Date(t).toISOString(), end: new Date(e).toISOString() },
    };
    const j = await gql(ROWS_Q, { o: ORG, f });
    out.push(...((((j.data || {}).posts || {}).edges) || []).map((x) => x.node));
  }
  const seen = new Set();
  return out.filter((p) => (seen.has(p.id) ? false : seen.add(p.id)));
}

async function deletePost(id) {
  const j = await gql(`mutation($i:DeletePostInput!){ deletePost(input:$i){ __typename } }`, { i: { id } });
  return !!(j.data && j.data.deletePost);
}

async function scheduledCount(channelId) {
  const q = `query($o:OrganizationId!,$f:PostsFiltersInput!){posts(input:{organizationId:$o,filter:$f}){edges{node{id status dueAt}}}}`;
  const now = Date.now();
  let n = 0;
  for (let t = now - 864e5; t < now + 14 * 864e5; t += 4 * 864e5) {
    const e = Math.min(t + 4 * 864e5, now + 14 * 864e5);
    const f = {
      channelIds: [channelId], status: ["scheduled"],
      dueAt: { start: new Date(t).toISOString(), end: new Date(e).toISOString() },
    };
    const j = await gql(q, { o: ORG, f });
    n += (((j.data || {}).posts || {}).edges || []).length;
  }
  return n;
}

function readState() {
  try { return JSON.parse(fs.readFileSync(STATE_FILE, "utf8")); } catch (_) { return {}; }
}

function acquireLock() {
  try {
    const fd = fs.openSync(LOCK_FILE, "wx");
    fs.writeSync(fd, String(process.pid));
    fs.closeSync(fd);
    return true;
  } catch (_) {
    try {
      const age = Date.now() - fs.statSync(LOCK_FILE).mtimeMs;
      if (age > 15 * 60000) { fs.unlinkSync(LOCK_FILE); return acquireLock(); }
    } catch (_) { /* egal */ }
    return false;
  }
}

function releaseLock() {
  try { fs.unlinkSync(LOCK_FILE); } catch (_) { /* egal */ }
}

async function main() {
  const date = arg("--date", todayLocal());
  const lang = arg("--lang", langFor(date));
  const dueAt = dueAtFor(date);
  if (!LANGS.includes(lang)) throw new Error("Unbekannte Sprache: " + lang);
  if (!TOKEN) throw new Error("Buffer-Token fehlt in ~/.n8n/agent/config.json");

  const state = readState();
  state[date] = state[date] || {};

  console.log(`Story-Routine ${date} · Sprache ${lang} · ${dueAt}${DRY ? " (dry)" : ""}`);

  for (const platform of PLATFORMS) {
    if (!DRY && !FORCE && state[date][platform]) {
      console.log(`  ${platform.padEnd(13)} bereits geplant: ${state[date][platform]}`);
      continue;
    }
    const cid = CH[platform];
    if (!cid) { console.log(`  ${platform.padEnd(13)} kein Kanal konfiguriert`); continue; }

    const built = buildPost({
      platform, lang, date,
      clipTitle: TITLES[lang],
      topic: "story",
    });
    const url = `https://pixelmaps.org/clips/story/story-${lang}.mp4`;
    const metadata = platform === "YouTubeShorts"
      ? { youtube: { title: built.title, categoryId: "22", privacy: "public" } }
      : platform === "Instagram"
        ? { instagram: { type: "reel", shouldShareToFeed: true } }
        : {};
    const input = {
      text: built.text,
      channelId: cid,
      assets: [{ video: { url, metadata: { title: built.title } } }],
      metadata,
      schedulingType: platform === "Instagram" ? "notification" : "automatic",
      mode: "customScheduled",
      dueAt,
      needsApproval: false,
    };

    if (DRY) {
      console.log(`  ${platform.padEnd(13)} ${built.title}`);
      console.log(`  ${" ".repeat(13)} ${built.text.split("\n").slice(0, 2).join(" / ")}`);
      console.log(`  ${" ".repeat(13)} ${url}`);
      continue;
    }

    let n = await scheduledCount(cid);
    if (n >= 10) {
      // Buffer Free erlaubt nur 10 geplante Posts pro Kanal. Damit der
      // taegliche 14:00-Story-Post trotzdem Platz hat, weicht der am
      // weitesten entfernte Queue-Post (er wird vom 06:00-Job ohnehin
      // nachgefuellt).
      const rows = (await scheduledRows(cid)).sort((a, b) => Date.parse(b.dueAt) - Date.parse(a.dueAt));
      const far = rows[0];
      if (far && (await deletePost(far.id))) {
        n--;
        console.log(`  ${platform.padEnd(13)} Slot freigemacht (${far.dueAt} ${far.id})`);
      }
    }
    if (n >= 10) {
      console.log(`  ${platform.padEnd(13)} übersprungen: ${n}/10 Slots belegt`);
      continue;
    }
    try {
      const j = await gql(
        `mutation($i:CreatePostInput!){ createPost(input:$i){ ... on PostActionSuccess{ post{ id } } ... on MutationError{ message } } }`,
        { i: input },
      );
      const d = j.data?.createPost;
      if (d && d.post) {
        state[date][platform] = d.post.id;
        fs.writeFileSync(STATE_FILE, JSON.stringify(state, null, 2) + "\n");
        console.log(`  ${platform.padEnd(13)} OK ${d.post.id}`);
      } else {
        console.log(`  ${platform.padEnd(13)} FEHLER ${d?.message || JSON.stringify(j).slice(0, 140)}`);
      }
    } catch (e) {
      console.log(`  ${platform.padEnd(13)} FEHLER ${e.message}`);
    }
    await sleep(1300); // Buffer-Rate-Limit
  }
}

if (!DRY && !acquireLock()) {
  console.log("Lock aktiv – ein anderer Story-Lauf arbeitet bereits. Abbruch.");
  process.exit(0);
}
main()
  .catch((e) => { console.error("FATAL", e.message); process.exitCode = 1; })
  .finally(() => { if (!DRY) releaseLock(); });
