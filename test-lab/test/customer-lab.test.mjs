// What this is: tests for the customer lab: the lab loader, the panel runner, the run ledger and the baseline.
// Why it exists: a lab result is only worth keeping if a bad test, a missing reader group or an undeleted promo code fails.
// How to use it: node --test test/customer-lab.test.mjs (also part of scripts/check-test-lab.sh).
// Next step: when a lab script gains a rule, add a case here that shows it failing first.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { loadLab, loadConfig, coverageGaps, checkSchema } from "../scripts/customer-lab/lib.mjs";
import { planJobs, estimate, score, main as panel } from "../scripts/customer-lab/panel.mjs";
import { checkLedger, rowProblems, appendRow } from "../scripts/customer-lab/ledger.mjs";
import { compare } from "../scripts/customer-lab/baseline.mjs";

const DEMO = "examples/customer-lab";
const config = loadConfig();
const copyDemo = () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "lab-"));
  fs.cpSync(DEMO, dir, { recursive: true });
  return dir;
};
const testFile = (dir) => path.join(dir, "tests", "demo-notes", "hero.json");

test("the demo lab loads and its persona set covers the product", () => {
  const lab = loadLab(DEMO, config);
  assert.equal(Object.keys(lab.personas).length, 3);
  assert.deepEqual(coverageGaps(lab, "demo-notes", ["calm-reader", "worried-texter", "needs-space"]), []);
});

test("a set that drops a reader group or the control is refused", () => {
  const lab = loadLab(DEMO, config);
  const gaps = coverageGaps(lab, "demo-notes", ["worried-texter"]);
  assert.ok(gaps.some((g) => g.includes("control calm-reader")));
  assert.ok(gaps.some((g) => g.includes("stratum distant")));
});

test("a persona marked sourced without enough evidence fails the load", () => {
  const dir = copyDemo();
  const f = path.join(dir, "registry", "personas", "needs-space.json");
  const p = JSON.parse(fs.readFileSync(f, "utf8"));
  p.status = "sourced";
  fs.writeFileSync(f, JSON.stringify(p));
  assert.throws(() => loadLab(dir, config), /distant has 1 findings, needs 2/);
});

test("the plan asks each reader each question, and both orders of the pick", () => {
  const lab = loadLab(DEMO, config);
  const t = JSON.parse(fs.readFileSync(testFile(DEMO), "utf8"));
  const jobs = planJobs(t, lab);
  assert.equal(jobs.length, 3 * 3 + 3 * 2);
  assert.ok(estimate(jobs, config).usd > 0);
});

test("a decoy that does not score lowest makes the test void", () => {
  const lab = loadLab(DEMO, config);
  const t = JSON.parse(fs.readFileSync(testFile(DEMO), "utf8"));
  const answers = planJobs(t, lab).map(([tag, , qs]) => [tag, { answers: Object.fromEntries(qs.map((q) => [q.id, q.type === "noul" ? { noul: tag[3] === "decoy" ? 0.9 : 0.5 } : { probabilities: { plain: 0.5, promise: 0.3, decoy: 0.2 } }])) }]);
  assert.equal(score(t, lab, answers, config)["1_hero"].verdict, "void");
});

test("an unsealed test, or one changed after sealing, will not run", async () => {
  const dir = copyDemo();
  assert.equal(await panel(["--lab", dir, "--test", testFile(dir), "--run", "--judge", "node test-support/fake-jev.mjs"]), 1);
  assert.equal(await panel(["--lab", dir, "--test", testFile(dir), "--seal"]), 0);
  const t = JSON.parse(fs.readFileSync(testFile(dir), "utf8"));
  t.tests["1_hero"].stimuli.plain = "changed after the seal";
  fs.writeFileSync(testFile(dir), JSON.stringify(t));
  assert.equal(await panel(["--lab", dir, "--test", testFile(dir), "--run", "--judge", "node test-support/fake-jev.mjs"]), 1);
});

test("a sealed run writes its folder and one ledger line that passes the check", async () => {
  const dir = copyDemo();
  await panel(["--lab", dir, "--test", testFile(dir), "--seal"]);
  assert.equal(await panel(["--lab", dir, "--test", testFile(dir), "--run", "--judge", "node test-support/fake-jev.mjs", "--date", "2026-01-03"]), 0);
  const { rows, problems } = checkLedger(dir, config);
  assert.deepEqual(problems, []);
  assert.equal(rows.length, 2);
  const row = rows[1];
  assert.equal(row.kind, "jev_panel");
  assert.equal(row.scores[0].leader, "plain");
  assert.ok(fs.existsSync(path.join(dir, row.run_folder, "report.html")));
});

test("a promo code with no deleted_at fails the ledger check", () => {
  const dir = copyDemo();
  const row = JSON.parse(fs.readFileSync(path.join(dir, "ledger", "runs.jsonl"), "utf8").trim());
  row.run_id = "2026-01-02-demo-notes-promo-test-2";
  row.promo_codes[0].deleted_at = null;
  const problems = rowProblems(dir, row, [], config);
  assert.ok(problems.some((p) => p.includes("has no deleted_at")));
  assert.throws(() => appendRow(dir, row, config), /not appended/);
});

test("a ledger line that does not fit the schema is refused", () => {
  assert.ok(checkSchema({ schema_version: "lab-run.v1" }, "lab-run.v1.schema.json").length > 0);
});

test("the baseline keeps the champion unless a leader beats it by more than the tie band", () => {
  const meta = { run_id: "r2", comparable_key: "k" };
  const base = { slots: { "home-hero": { champion: "plain", mean: 0.6, comparable_key: "k" } } };
  const res = (plain, promise) => ({ t: { slot: "home-hero", verdict: "leader", means: { plain, promise }, leader: promise > plain ? "promise" : "plain", mean: Math.max(plain, promise) } });
  assert.equal(compare(meta, res(0.6, 0.63), base, config).lines[0].outcome, "holds");
  const won = compare(meta, res(0.6, 0.7), base, config);
  assert.equal(won.lines[0].outcome, "beats");
  assert.equal(won.next.slots["home-hero"].champion, "promise");
  assert.equal(compare({ ...meta, comparable_key: "other" }, res(0.6, 0.7), base, config).lines[0].outcome, "new-series");
  assert.equal(compare(meta, res(0.6, 0.7), { slots: {} }, config).lines[0].outcome, "first");
});
