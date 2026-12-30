#!/usr/bin/env node
/**
 * baseline.mjs: compares a lab run with each slot's current champion, and keeps the champion file.
 *
 * What this is: the step that turns single runs into a record of growth. Each product has one baseline file that
 *   names the champion copy for each slot and the run that set it.
 * Why it exists: a run alone says which line led today. Only a baseline says whether today's copy beats last month's.
 * How to use it: node scripts/customer-lab/baseline.mjs compare --lab <dir> --run <run id>. Add --promote to write
 *   new champions to baselines/<product>.json. Only a leader that beats the champion by more than the tie band is promoted.
 * Next step: put the champion into the copy job for its slot. No script changes the live site.
 */
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { loadConfig, readJson, DEFAULT_CONFIG } from "./lib.mjs";

/** One line per slot: what the run says against the champion. Pure. */
export function compare(runMeta, results, baseline, config) {
  const lines = [];
  const next = structuredClone(baseline);
  for (const [name, r] of Object.entries(results)) {
    if (!r.means) continue;
    const champ = baseline.slots[r.slot];
    const entry = { champion: r.leader, text_from_test: name, mean: r.mean, run_id: runMeta.run_id, comparable_key: runMeta.comparable_key };
    if (r.verdict === "void") { lines.push({ slot: r.slot, outcome: "void", note: "decoy did not score lowest; nothing changes" }); continue; }
    if (!champ) {
      lines.push({ slot: r.slot, outcome: r.verdict === "close" ? "first-close" : "first", note: `no champion yet; ${r.leader} at ${r.mean.toFixed(2)}` });
      if (r.verdict === "leader") next.slots[r.slot] = entry;
      continue;
    }
    if (champ.comparable_key !== runMeta.comparable_key) {
      lines.push({ slot: r.slot, outcome: "new-series", note: "personas, questions or model changed; start a new series before comparing" });
      continue;
    }
    const champMean = r.means[champ.champion];
    if (champMean == null) { lines.push({ slot: r.slot, outcome: "no-champion-in-test", note: `the test did not include the champion ${champ.champion}` }); continue; }
    const gain = r.mean - champMean;
    if (r.leader !== champ.champion && gain > config.decision.tie_band && r.verdict === "leader") {
      lines.push({ slot: r.slot, outcome: "beats", note: `${r.leader} beats ${champ.champion} by ${gain.toFixed(2)}` });
      next.slots[r.slot] = { ...entry, previous: champ.champion };
    } else {
      lines.push({ slot: r.slot, outcome: "holds", note: `${champ.champion} holds (${champMean.toFixed(2)} against ${r.leader} ${r.mean.toFixed(2)})` });
    }
  }
  return { lines, next };
}

export function main(argv = process.argv.slice(2)) {
  const val = (n) => { const i = argv.indexOf(n); return i >= 0 ? argv[i + 1] : undefined; };
  const root = val("--lab");
  const runId = val("--run");
  if (argv[0] !== "compare" || !root || !runId) {
    console.error("usage: baseline.mjs compare --lab <dir> --run <run id> [--promote]");
    return 2;
  }
  const config = loadConfig(val("--config") || DEFAULT_CONFIG);
  const folder = path.join(root, config.paths.runs, runId);
  const run = readJson(path.join(folder, "run.json"));
  const results = readJson(path.join(folder, "results.json"));
  const file = path.join(root, config.paths.baselines, `${run.test.product}.json`);
  const baseline = fs.existsSync(file) ? readJson(file) : { schema_version: "lab-baseline.v1", product: run.test.product, slots: {} };
  const { lines, next } = compare({ run_id: runId, comparable_key: run.comparable_key }, results, baseline, config);
  for (const l of lines) console.log(`${l.slot}: ${l.outcome}. ${l.note}`);
  if (argv.includes("--promote")) {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, `${JSON.stringify(next, null, 2)}\n`);
    console.log(`wrote ${path.relative(root, file)}`);
  }
  return 0;
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  try { process.exit(main()); } catch (e) { console.error(e.message); process.exit(1); }
}
