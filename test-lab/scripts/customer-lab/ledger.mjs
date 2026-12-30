#!/usr/bin/env node
/**
 * ledger.mjs: keeps and checks a customer lab's run ledger.
 *
 * What this is: the one door to ledger/runs.jsonl, the log of every lab run. append adds a line; check proves the log is sound.
 * Why it exists: test runs, dry runs and promo code tests were done and then lost. Now each one leaves a line and a
 *   folder of evidence, and a 100 percent off code that was never deleted fails the check.
 * How to use it: node scripts/customer-lab/ledger.mjs check --lab <dir> [--against <git ref>].
 *   node scripts/customer-lab/ledger.mjs append --lab <dir> --row <file.json>.
 * Next step: add the check to the lab repo's pre-commit hook and CI, so a bad line never lands.
 */
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { pathToFileURL } from "node:url";
import { checkSchema, loadConfig, readJson, DEFAULT_CONFIG } from "./lib.mjs";

const ledgerPath = (root, config) => path.join(root, config.paths.ledger);

export function readRows(root, config) {
  const f = ledgerPath(root, config);
  if (!fs.existsSync(f)) return [];
  return fs.readFileSync(f, "utf8").split("\n").filter((l) => l.trim()).map((l, i) => {
    try { return JSON.parse(l); } catch { throw new Error(`${config.paths.ledger} line ${i + 1} is not JSON`); }
  });
}

/** Every problem with one row, given the rows before it. */
export function rowProblems(root, row, earlier, config) {
  const at = `run ${row.run_id || "(no id)"}`;
  const out = checkSchema(row, "lab-run.v1.schema.json").map((p) => `${at}: ${p}`);
  if (earlier.some((r) => r.run_id === row.run_id)) out.push(`${at}: run_id is used twice`);
  if (row.run_id && row.date && !row.run_id.startsWith(row.date)) out.push(`${at}: run_id must start with its date`);
  const folder = row.run_folder && path.join(root, row.run_folder);
  if (folder && !fs.existsSync(folder)) out.push(`${at}: run folder ${row.run_folder} does not exist`);
  else for (const e of row.evidence || []) if (!fs.existsSync(path.join(folder, e))) out.push(`${at}: evidence ${e} is not in ${row.run_folder}`);
  if (row.kind === "promo_test" && !(row.promo_codes || []).length) out.push(`${at}: a promo_test lists no promo codes`);
  for (const c of row.promo_codes || []) {
    if (!config.promo_codes.stores.includes(c.store)) out.push(`${at}: promo code store ${c.store} is not allowed`);
    if (!c.deleted_at) out.push(`${at}: promo code ${c.code_id} on ${c.store} has no deleted_at. Delete the code in the store, then record when`);
    else if (Date.parse(c.deleted_at) < Date.parse(c.created_at)) out.push(`${at}: promo code ${c.code_id} was deleted before it was made`);
  }
  return out;
}

export function checkLedger(root, config, against) {
  const rows = readRows(root, config);
  const problems = [];
  rows.forEach((r, i) => problems.push(...rowProblems(root, r, rows.slice(0, i), config)));
  if (against) {
    let old = "";
    try { old = execFileSync("git", ["-C", root, "show", `${against}:${config.paths.ledger}`], { encoding: "utf8" }); } catch { old = ""; }
    const now = fs.existsSync(ledgerPath(root, config)) ? fs.readFileSync(ledgerPath(root, config), "utf8") : "";
    if (old && !now.startsWith(old)) problems.push(`${config.paths.ledger} changed an old line. The ledger only grows: add a new line instead`);
  }
  return { rows, problems };
}

export function appendRow(root, row, config) {
  const rows = readRows(root, config);
  const problems = rowProblems(root, row, rows, config);
  if (problems.length) throw new Error(`not appended:\n  ${problems.join("\n  ")}`);
  fs.mkdirSync(path.dirname(ledgerPath(root, config)), { recursive: true });
  fs.appendFileSync(ledgerPath(root, config), `${JSON.stringify(row)}\n`);
}

export function main(argv = process.argv.slice(2)) {
  const [cmd] = argv;
  const val = (n) => { const i = argv.indexOf(n); return i >= 0 ? argv[i + 1] : undefined; };
  const root = val("--lab");
  const config = loadConfig(val("--config") || DEFAULT_CONFIG);
  if (!root || !["check", "append"].includes(cmd)) {
    console.error("usage: ledger.mjs check --lab <dir> [--against <ref>] | ledger.mjs append --lab <dir> --row <file.json>");
    return 2;
  }
  if (cmd === "append") {
    appendRow(root, readJson(val("--row")), config);
    console.log("appended");
    return 0;
  }
  const { rows, problems } = checkLedger(root, config, val("--against"));
  if (problems.length) {
    console.error(`ledger check failed, ${problems.length} problem(s):\n  ${problems.join("\n  ")}`);
    return 1;
  }
  const open = rows.flatMap((r) => r.promo_codes || []).length;
  console.log(`ledger ok: ${rows.length} runs, ${open} promo codes, all deleted`);
  return 0;
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  try { process.exit(main()); } catch (e) { console.error(e.message); process.exit(1); }
}
