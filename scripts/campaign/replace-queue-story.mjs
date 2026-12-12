#!/usr/bin/env node
// Ersetzt ALLE geplanten Buffer-Posts durch die neuen Story-Clips
// (neuronale Stimme), ohne Zeitplan oder Kanal zu aendern.
//
//   node scripts/campaign/replace-queue-story.mjs --dry
//   node scripts/campaign/replace-queue-story.mjs --tag 20261212b
//
// Pro Kalendertag (Europe/Berlin) laeuft dieselbe Story-Sprache auf allen
// drei Kanaelen. Sie ist bewusst eine andere als die Sprache des 14:00-
// Story-Posts, damit pro Tag nicht zweimal dieselbe Sprache erscheint.
process.env.TZ = process.env.TZ || "Europe/Berlin";

import fs from "fs";
import os from "os";
import path from "path";
import { createRequire } from "module";
import { fileURLToPath } from "url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);
const { buildPost, STORY_TITLES } = require("./post-text.cjs");

const CFG = JSON.parse(fs.readFileSync(path.join(os.homedir(), ".n8n/agent/config.json"), "utf8"));
const ORG = CFG.bufferOrgId || "6aafe8c03cf501260e7e406c";
const CH = CFG.bufferChannels || {};
const H = { Authorization: "Bearer " + CFG.bufferAccessToken, "Content-Type": "application/json" };
const DRY = process.argv.includes("--dry");
const arg = (n, d) => (process.argv.indexOf(n) > -1 ? process.argv[process.argv.indexOf(n) + 1] : d);
const TAG = arg("--tag", new Date().toISOString().slice(0, 10).replace(/-/g, ""));
const LIMIT = Number(arg("--limit", "0")) || 0;

const LANGS = ["de", "en", "fr", "es", "it", "nl", "pl", "pt", "tr", "ru", "zh", "hi"];
const ANCHOR = Date.parse("2026-12-11T00:00:00Z") / 86400000;
const dayIndex = (date) => Math.floor(Date.parse(date + "T00:00:00Z") / 86400000);
const langFor = (date) => LANGS[(((dayIndex(date) - ANCHOR) % LANGS.length) + LANGS.length) % LANGS.length];
// +6: Story des Tages (14:00) und Queue-Story (17:00) sprechen nie dieselbe Sprache.
const queueLangFor = (date) => LANGS[(LANGS.indexOf(langFor(date)) + 6) % LANGS.length];

const gql = async (q, v) => {
  const r = await fetch("https://api.buffer.com", { method: "POST", headers: H, body: JSON.stringify({ query: q, variables: v }) });
  const j = await r.json();
  if (j.errors && j.errors.length) throw new Error(j.errors[0].message);
  return j;
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const ROWS_Q = `query($o:OrganizationId!,$f:PostsFiltersInput!){posts(input:{organizationId:$o,filter:$f,sort:[{field:dueAt,direction:asc}]}){edges{node{id channelId status dueAt text assets{source}}}}}`;

async function scheduled(cid) {
  const now = Date.now();
  const out = [];
  for (let t = now - 2 * 864e5; t < now + 20 * 864e5; t += 4 * 864e5) {
    const e = Math.min(t + 4 * 864e5, now + 20 * 864e5);
    const j = await gql(ROWS_Q, { o: ORG, f: { channelIds: [cid], status: ["scheduled"], dueAt: { start: new Date(t).toISOString(), end: new Date(e).toISOString() } } });
    out.push(...((j.data?.posts?.edges || []).map((x) => x.node)));
  }
  const seen = new Set();
  return out.filter((p) => (seen.has(p.id) ? false : seen.add(p.id)));
}

const berlinDate = (iso) =>
  new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Berlin", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date(iso));

function platformOf(cid) {
  return Object.entries(CH).find(([, v]) => v === cid)?.[0];
}

(async () => {
  let edited = 0, failed = 0;
  outer: for (const [platform, cid] of Object.entries(CH)) {
    if (!cid) continue;
    const rows = await scheduled(cid);
    console.log(`### ${platform}: ${rows.length} geplant`);
    for (const p of rows) {
      if (LIMIT && edited + failed >= LIMIT) break outer;
      const date = berlinDate(p.dueAt);
      const lang = queueLangFor(date);
      const built = buildPost({ platform, lang, date, clipTitle: STORY_TITLES[lang], topic: "story" });
      const url = `https://pixelmaps.org/clips/story/story-${lang}.mp4?v=${TAG}`;
      const metadata = platform === "YouTubeShorts"
        ? { youtube: { title: built.title, categoryId: "22", privacy: "public" } }
        : platform === "Instagram"
          ? { instagram: { type: "reel", shouldShareToFeed: true } }
          : {};
      const input = {
        id: p.id,
        text: built.text,
        assets: [{ video: { url, metadata: { title: built.title } } }],
        metadata,
        aiAssisted: false,
      };
      console.log(`${DRY ? "DRY" : "SET"} ${p.dueAt} ${lang} ${url}`);
      if (DRY) { edited++; continue; }
      try {
        const j = await gql(
          `mutation($i:EditPostInput!){ editPost(input:$i){ ... on PostActionSuccess{ post{ id } } ... on MutationError{ message } } }`,
          { i: input },
        );
        const d = j.data?.editPost;
        if (d && d.post) { edited++; console.log(`    OK ${d.post.id}`); }
        else { failed++; console.log(`    FEHLER ${d?.message || JSON.stringify(j).slice(0, 160)}`); }
      } catch (e) {
        failed++;
        console.log(`    FEHLER ${e.message}`);
      }
      await sleep(1300); // Buffer-Rate-Limit (15-Minuten-Fenster)
    }
  }
  console.log(`Fertig – ${edited} ersetzt, ${failed} Fehler${DRY ? " (dry)" : ""}`);
  if (failed) process.exitCode = 1;
})().catch((e) => { console.error("FATAL", e.message); process.exit(1); });
