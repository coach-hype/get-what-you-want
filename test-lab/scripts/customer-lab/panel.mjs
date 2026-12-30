#!/usr/bin/env node
/**
 * panel.mjs: runs one message test from a customer lab and keeps every answer.
 *
 * What this is: the one panel runner. It reads a sealed test, its personas and the question bank, asks the judge,
 *   and writes a run folder, a report and one ledger line.
 * Why it exists: panels written one at a time were thrown away after use, and their readers drifted. Here the
 *   readers, questions and rules come from the lab, and every run is kept.
 * How to use it: node scripts/customer-lab/panel.mjs --lab <dir> --test <file> shows the plan and cost and calls nothing.
 *   --seal fixes the test file. --run asks the judge (the command in customer-lab.config.json, or --judge "<cmd>").
 * Next step: run node scripts/customer-lab/baseline.mjs compare --lab <dir> --run <run id> on the new run.
 */
import fs from "node:fs";
import path from "node:path";
import { spawn } from "node:child_process";
import { pathToFileURL } from "node:url";
import { loadLab, loadConfig, readJson, hashOf, checkSchema, coverageGaps, fits, DEFAULT_CONFIG } from "./lib.mjs";

function arg(argv, name) {
  const i = argv.indexOf(name);
  return i >= 0 ? argv[i + 1] : undefined;
}

/** The same choice question with its options in reverse order (position bias control). */
export function flip(q) {
  return { ...q, criteria: Object.fromEntries(Object.entries(q.criteria).reverse()) };
}

export const sealHash = (test) => {
  const { sealed, status, ...rest } = test;
  return hashOf(rest);
};

/** Every judge call the test needs, as [tag, state, questions]. Pure: no calls made. */
export function planJobs(test, lab) {
  const jobs = [];
  for (const pid of test.persona_set) {
    const p = lab.personas[pid];
    if (p.read === false) continue; // a no-read control is for story quizzes; a message test has nothing to answer cold
    const who = p.card;
    for (const [name, t] of Object.entries(test.tests)) {
      const qs = (t.questions || []).map((id) => {
        if (!lab.questions[id]) throw new Error(`test ${name} names question ${id}, which is not in the bank`);
        return lab.questions[id];
      });
      if (t.stimuli) {
        for (const [k, text] of Object.entries(t.stimuli)) {
          const state = { shopper: who, stimulus: text };
          if (t.offer) Object.assign(state, { offer: t.offer, price_usd: t.price_usd });
          if (qs.length) jobs.push([[name, "score", pid, k], state, qs]);
          if (t.after_choice) {
            jobs.push([[name, "after", pid, k, "fwd"], state, [t.after_choice]]);
            jobs.push([[name, "after", pid, k, "rev"], state, [flip(t.after_choice)]]);
          }
        }
        if (t.blank && qs.length) jobs.push([[name, "score", pid, "blank"], { shopper: who, stimulus: t.blank }, qs]);
        if (t.pick_one) {
          const q = { ...t.pick_one, type: "choice", criteria: { ...t.stimuli } };
          jobs.push([[name, "pick", pid, "fwd"], { shopper: who }, [q]]);
          jobs.push([[name, "pick", pid, "rev"], { shopper: who }, [flip(q)]]);
        }
      }
      if (t.choice) {
        const state = { shopper: who, offer: t.offer };
        jobs.push([[name, "choice", pid, "fwd"], state, [t.choice]]);
        jobs.push([[name, "choice", pid, "rev"], state, [flip(t.choice)]]);
      }
    }
  }
  return jobs;
}

export function estimate(jobs, config) {
  const j = config.judge;
  const tokens = jobs.reduce((n, [, state, qs]) => n + Math.floor(JSON.stringify({ state, questions: qs }).length / j.chars_per_token) + j.overhead_tokens_per_call, 0);
  return { calls: jobs.length, tokens, usd: (tokens * j.usd_per_million_input_tokens) / 1e6 };
}

const mean = (xs) => xs.reduce((a, b) => a + b, 0) / xs.length;

/** Counts the answers into results. Plain code, no model. */
export function score(test, lab, answers, config) {
  const R = new Map(answers.map(([tag, reply]) => [JSON.stringify(tag), reply.answers]));
  const get = (tag) => {
    const a = R.get(JSON.stringify(tag));
    if (!a) throw new Error(`no answer for ${tag.join(" / ")}`);
    return a;
  };
  const readers = test.persona_set.filter((id) => lab.personas[id].read !== false);
  const out = {};
  for (const [name, t] of Object.entries(test.tests)) {
    const r = { slot: t.slot, verdict: "none" };
    if (t.stimuli && t.questions?.length) {
      const keys = [...Object.keys(t.stimuli), ...(t.blank ? ["blank"] : [])];
      const means = {};
      const perQuestion = {};
      for (const k of keys) {
        perQuestion[k] = Object.fromEntries(t.questions.map((q) => [q, mean(readers.map((s) => get([name, "score", s, k])[q].noul))]));
        means[k] = mean(Object.values(perQuestion[k]));
      }
      const real = Object.keys(t.stimuli).filter((k) => k !== t.decoy);
      const top = [...real].sort((a, b) => means[b] - means[a]);
      const isVoid = Boolean(t.decoy) && config.decision.decoy_must_score_lowest && means[t.decoy] >= Math.min(...real.map((k) => means[k]));
      const close = top.length > 1 && means[top[0]] - means[top[1]] < config.decision.tie_band;
      Object.assign(r, { means, per_question: perQuestion, verdict: isVoid ? "void" : close ? "close" : "leader", leader: top[0], mean: means[top[0]] });
      if (top[1]) Object.assign(r, { runner_up: top[1], runner_up_mean: means[top[1]] });
      const strata = lab.products[test.product]?.strata || [];
      r.by_stratum = Object.fromEntries(strata.map((s) => {
        const ids = readers.filter((id) => fits(lab.personas[id], s.match));
        return [s.id, ids.length ? Object.fromEntries(keys.map((k) => [k, mean(ids.map((id) => mean(t.questions.map((q) => get([name, "score", id, k])[q].noul))))])) : null];
      }));
      if (t.groups) r.groups = Object.fromEntries(Object.entries(t.groups).map(([g, ks]) => [g, [...ks].sort((a, b) => means[b] - means[a])[0]]));
    }
    const share = (kind, qid) => {
      const tot = {};
      const wins = {};
      for (const o of ["fwd", "rev"]) {
        const part = {};
        for (const s of readers) for (const [n, p] of Object.entries(get([name, kind, s, o])[qid].probabilities)) {
          part[n] = (part[n] || 0) + p / readers.length / 2;
          tot[n] = (tot[n] || 0) + p / readers.length / 2;
        }
        wins[o] = Object.keys(part).sort((a, b) => part[b] - part[a])[0];
      }
      return { shares: tot, winner_forward: wins.fwd, winner_reversed: wins.rev, orders_agree: wins.fwd === wins.rev };
    };
    if (t.pick_one) r.pick = share("pick", t.pick_one.id);
    if (t.choice) r.choice = share("choice", t.choice.id);
    if (t.after_choice) {
      r.after_choice = Object.fromEntries(Object.keys(t.stimuli).map((k) => {
        const part = {};
        for (const s of readers) for (const o of ["fwd", "rev"]) for (const [n, p] of Object.entries(get([name, "after", s, k, o])[t.after_choice.id].probabilities)) part[n] = (part[n] || 0) + p / readers.length / 2;
        return [k, part];
      }));
    }
    out[name] = r;
  }
  return out;
}

const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

export function report(test, results, meta) {
  const sec = Object.entries(results).map(([name, r]) => {
    let body = `<p>${esc(test.tests[name].what)}</p>`;
    if (r.means) {
      const verdict = r.verdict === "void" ? "VOID: the decoy did not score lowest, so these numbers do not count."
        : r.verdict === "close" ? `Close call: ${r.leader} and ${r.runner_up} are within the tie band. Keep both for a real split test.`
          : `Leader: ${r.leader}.`;
      body += `<p><b>${esc(verdict)}</b></p><table><tr><th>Option</th><th>Mean</th></tr>${Object.entries(r.means).sort((a, b) => b[1] - a[1]).map(([k, v]) => `<tr><td>${esc(k)}</td><td>${v.toFixed(2)}</td></tr>`).join("")}</table>`;
    }
    for (const key of ["pick", "choice"]) if (r[key]) body += `<p>${key === "pick" ? "Pick one" : "Choice"}, both orders. Forward: ${esc(r[key].winner_forward)}. Reversed: ${esc(r[key].winner_reversed)}.</p>`;
    return `<section><h2>${esc(name)}</h2>${body}</section>`;
  }).join("");
  return `<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>${esc(test.id)}</title>`
    + `<style>body{font:17px/1.5 sans-serif;max-width:900px;margin:auto;padding:20px}table{border-collapse:collapse}td,th{border:1px solid silver;padding:4px 8px}</style>`
    + `<h1>${esc(test.id)}: simulated panel</h1><p>Simulated readers, judged by a model. Not real buyers. No script picks the copy that ships.</p>${sec}`
    + `<p>${meta.calls} calls, ${meta.tokens} input tokens, $${meta.usd.toFixed(4)}. Model: ${esc(meta.models.join(", "))}.</p>`;
}

function askOnce(cmd, payload) {
  return new Promise((resolve) => {
    const child = spawn(cmd[0], cmd.slice(1), { stdio: ["pipe", "pipe", "pipe"] });
    let out = "";
    let err = "";
    child.stdout.on("data", (d) => (out += d));
    child.stderr.on("data", (d) => (err += d));
    child.on("close", (code) => resolve({ code, out, err }));
    child.stdin.end(JSON.stringify(payload));
  });
}

async function runAll(jobs, cmd, config) {
  const results = new Array(jobs.length);
  let next = 0;
  const worker = async () => {
    while (next < jobs.length) {
      const i = next++;
      const [tag, state, questions] = jobs[i];
      let last;
      for (let tries = 0; tries < config.judge.retries; tries++) {
        last = await askOnce(cmd, { state, questions });
        if (last.code === 0) break;
        await new Promise((r) => setTimeout(r, 1000 * 2 ** tries));
      }
      if (last.code !== 0) throw new Error(`judge failed on ${tag.join(" / ")}: ${(last.out + last.err).slice(0, 300)}`);
      results[i] = [tag, JSON.parse(last.out)];
    }
  };
  await Promise.all(Array.from({ length: config.judge.concurrency }, worker));
  return results;
}

export async function main(argv = process.argv.slice(2)) {
  const root = arg(argv, "--lab");
  const testFile = arg(argv, "--test");
  if (!root || !testFile) {
    console.error("usage: panel.mjs --lab <dir> --test <file> [--seal] [--run] [--judge \"<cmd>\"] [--date YYYY-MM-DD] [--config <file>]");
    return 2;
  }
  const config = loadConfig(arg(argv, "--config") || DEFAULT_CONFIG);
  const lab = loadLab(root, config);
  const test = readJson(testFile);
  const problems = checkSchema(test, "message-test.v1.schema.json");
  const gaps = coverageGaps(lab, test.product, test.persona_set);
  const drafts = test.persona_set.filter((id) => lab.personas[id]?.status === "draft");
  if (drafts.length && !config.personas.allow_draft_personas) problems.push(`draft personas are not allowed: ${drafts.join(", ")}`);
  if (problems.length || gaps.length) {
    console.error(`test ${testFile} cannot run:\n  ${[...problems, ...gaps].join("\n  ")}`);
    return 1;
  }
  const jobs = planJobs(test, lab);
  const est = estimate(jobs, config);
  if (argv.includes("--seal")) {
    test.status = "sealed";
    test.sealed = { hash: sealHash(test), at: new Date().toISOString() };
    fs.writeFileSync(testFile, `${JSON.stringify(test, null, 2)}\n`);
    console.log(`sealed ${test.id} at ${test.sealed.hash}`);
    return 0;
  }
  if (!argv.includes("--run")) {
    console.log(`PLAN ONLY: no judge calls made. ${est.calls} calls, about ${est.tokens} input tokens, about $${est.usd.toFixed(4)}.`);
    if (drafts.length) console.log(`  ${drafts.length} of ${test.persona_set.length} personas are draft; the run will say so.`);
    return 0;
  }
  if (test.status !== "sealed" || test.sealed?.hash !== sealHash(test)) {
    console.error(`test ${test.id} is not sealed, or changed after it was sealed. Run with --seal first, then --run.`);
    return 1;
  }
  const judge = arg(argv, "--judge") ? arg(argv, "--judge").split(" ") : config.judge.command;
  const answers = await runAll(jobs, judge, config);
  const results = score(test, lab, answers, config);
  const tokens = answers.reduce((n, [, r]) => n + (r.input_tokens || 0), 0);
  const models = [...new Set(answers.map(([, r]) => r.model || r.returned || "unknown"))].sort();
  const date = arg(argv, "--date") || new Date().toISOString().slice(0, 10);
  const runId = `${date}-${test.product}-${test.id}`;
  const folder = path.join(config.paths.runs, runId);
  const abs = path.join(root, folder);
  fs.mkdirSync(abs, { recursive: true });
  const personaHash = hashOf(test.persona_set.map((id) => lab.personas[id]));
  const questionIds = [...new Set(Object.values(test.tests).flatMap((t) => t.questions || []))].sort();
  const questionHash = hashOf(questionIds.map((id) => lab.questions[id]));
  const comparable = hashOf({ personaHash, questionHash, models });
  const meta = { calls: answers.length, tokens, usd: (tokens * config.judge.usd_per_million_input_tokens) / 1e6, models };
  fs.writeFileSync(path.join(abs, "run.json"), `${JSON.stringify({ test, persona_hash: personaHash, question_hash: questionHash, comparable_key: comparable, config, drafts, meta }, null, 1)}\n`);
  fs.writeFileSync(path.join(abs, "raw.json"), `${JSON.stringify(answers, null, 1)}\n`);
  fs.writeFileSync(path.join(abs, "results.json"), `${JSON.stringify(results, null, 1)}\n`);
  fs.writeFileSync(path.join(abs, "report.html"), report(test, results, meta));
  const anyVoid = Object.values(results).some((r) => r.verdict === "void");
  const row = {
    schema_version: "lab-run.v1", run_id: runId, date, product: test.product, kind: "jev_panel", simulated: true, subject: test.id,
    persona_set: { ids: test.persona_set, hash: personaHash }, comparable_key: comparable,
    model: { name: "jev", reported: models.join(", ") }, cost_usd: Number(meta.usd.toFixed(6)),
    result: anyVoid ? "partial" : "done",
    summary: `${Object.keys(results).length} tests, ${Object.values(results).filter((r) => r.verdict === "void").length} void${drafts.length ? `, ${drafts.length} draft personas` : ""}`,
    scores: Object.entries(results).map(([name, r]) => ({ test: name, slot: r.slot, verdict: r.verdict, ...(r.leader ? { leader: r.leader, mean: r.mean } : {}), ...(r.runner_up ? { runner_up: r.runner_up, runner_up_mean: r.runner_up_mean } : {}) })),
    run_folder: folder, evidence: ["run.json", "raw.json", "results.json", "report.html"],
  };
  const { appendRow } = await import("./ledger.mjs");
  appendRow(root, row, config);
  console.log(`run ${runId}: ${answers.length} calls, $${meta.usd.toFixed(4)}. Report: ${path.join(folder, "report.html")}`);
  return 0;
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().then((c) => process.exit(c), (e) => { console.error(e.message); process.exit(1); });
}
