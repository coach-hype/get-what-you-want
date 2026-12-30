/**
 * lib.mjs: shared helpers for the customer lab.
 *
 * What this is: the one place the customer lab scripts load a lab, check a file against its schema and hash it.
 * Why it exists: each lab script would else keep its own copy of these steps, and the copies would drift.
 * How to use it: import { loadLab, checkSchema, hashOf, loadConfig } from "./lib.mjs".
 * Next step: read README.md for what a lab holds.
 */
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
export const REPO = path.resolve(HERE, "..", "..");
export const DEFAULT_CONFIG = path.join(REPO, "customer-lab.config.json");

export const readJson = (f) => JSON.parse(fs.readFileSync(f, "utf8"));

/** Settings come from the config file only; a lab may name its own with --config. */
export function loadConfig(file = DEFAULT_CONFIG) {
  return readJson(file);
}

/** A stable hash of a JSON value: keys sorted, so the same data always gives the same hash. */
export function hashOf(value) {
  const canon = (v) =>
    Array.isArray(v) ? v.map(canon)
      : v && typeof v === "object" ? Object.fromEntries(Object.keys(v).sort().map((k) => [k, canon(v[k])]))
        : v;
  return crypto.createHash("sha256").update(JSON.stringify(canon(value))).digest("hex").slice(0, 16);
}

const schemaCache = new Map();
function schemaFor(name) {
  if (!schemaCache.has(name)) schemaCache.set(name, readJson(path.join(REPO, "schemas", name)));
  return schemaCache.get(name);
}

/** Checks a value against a schema in schemas/. Node's own library only. Returns a list of problems. */
export function checkSchema(value, schemaName) {
  const root = schemaFor(schemaName);
  return walk(value, root, root, "$");
}

function walk(value, node, root, at) {
  if (node.$ref) return walk(value, node.$ref.slice(2).split("/").reduce((o, k) => o[k], root), root, at);
  const out = [];
  const kind = Array.isArray(value) ? "array" : value === null ? "null" : Number.isInteger(value) ? "integer" : typeof value;
  if ("const" in node && value !== node.const) return [`${at}: must be ${JSON.stringify(node.const)}`];
  if (node.enum && !node.enum.includes(value)) return [`${at}: not one of ${node.enum.join(", ")}`];
  if (node.type) {
    const types = [].concat(node.type);
    const ok = types.some((t) => (t === "number" ? typeof value === "number" : t === kind));
    if (!ok) return [`${at}: want ${types.join(" or ")}, got ${kind}`];
  }
  if (typeof value === "number") {
    if (node.minimum != null && value < node.minimum) out.push(`${at}: under ${node.minimum}`);
    if (node.maximum != null && value > node.maximum) out.push(`${at}: over ${node.maximum}`);
  }
  if (typeof value === "string") {
    if (node.minLength != null && value.length < node.minLength) out.push(`${at}: too short`);
    if (node.pattern && !new RegExp(node.pattern).test(value)) out.push(`${at}: does not match ${node.pattern}`);
  }
  if (Array.isArray(value)) {
    if (node.minItems != null && value.length < node.minItems) out.push(`${at}: needs ${node.minItems} items`);
    if (node.uniqueItems && new Set(value.map((v) => JSON.stringify(v))).size !== value.length) out.push(`${at}: items repeat`);
    if (node.items) value.forEach((v, i) => out.push(...walk(v, node.items, root, `${at}[${i}]`)));
  }
  if (kind === "object") {
    for (const k of node.required || []) if (!(k in value)) out.push(`${at}: missing ${k}`);
    const props = node.properties || {};
    for (const [k, v] of Object.entries(value)) {
      if (props[k]) out.push(...walk(v, props[k], root, `${at}.${k}`));
      else if (node.additionalProperties && typeof node.additionalProperties === "object") out.push(...walk(v, node.additionalProperties, root, `${at}.${k}`));
      else if (node.additionalProperties === false) out.push(`${at}: unknown field ${k}`);
    }
  }
  for (const part of node.allOf || []) {
    if (part.if && walk(value, part.if, root, at).length === 0 && part.then) out.push(...walk(value, part.then, root, at));
  }
  return out;
}

/** Loads a lab folder: dimensions, personas, questions and product coverage. Fails on the first bad file. */
export function loadLab(root, config = loadConfig()) {
  const f = (...p) => path.join(root, ...p);
  const problems = [];
  const need = (value, schema, file) => {
    for (const p of checkSchema(value, schema)) problems.push(`${path.relative(root, file)}: ${p}`);
    return value;
  };
  const dimsFile = f("registry", "dimensions.json");
  const dims = need(readJson(dimsFile), "persona-dimensions.v1.schema.json", dimsFile);
  const qFile = f("registry", "questions.json");
  const questions = need(readJson(qFile), "question-bank.v1.schema.json", qFile).questions;
  const personas = {};
  const pDir = f("registry", "personas");
  for (const name of fs.readdirSync(pDir).filter((n) => n.endsWith(".json")).sort()) {
    const file = path.join(pDir, name);
    const p = need(readJson(file), "persona.v1.schema.json", file);
    if (`${p.id}.json` !== name) problems.push(`registry/personas/${name}: file name must be ${p.id}.json`);
    for (const [d, v] of Object.entries(p.values || {})) {
      if (!dims.dimensions[d]) problems.push(`registry/personas/${name}: unknown dimension ${d}`);
      else if (!dims.dimensions[d].values[v]) problems.push(`registry/personas/${name}: ${d} has no value ${v}`);
    }
    if (p.status === "sourced") {
      for (const [d, v] of Object.entries(p.values || {})) {
        const ev = dims.dimensions[d]?.values[v]?.evidence || [];
        if (ev.length < config.personas.min_findings_per_value)
          problems.push(`registry/personas/${name}: marked sourced, but ${d}=${v} has ${ev.length} findings, needs ${config.personas.min_findings_per_value}`);
      }
    }
    personas[p.id] = p;
  }
  const products = {};
  const prDir = f("products");
  if (fs.existsSync(prDir)) {
    for (const name of fs.readdirSync(prDir).filter((n) => n.endsWith(".json")).sort()) {
      const file = path.join(prDir, name);
      const c = need(readJson(file), "product-coverage.v1.schema.json", file);
      for (const id of c.controls) if (!personas[id]) problems.push(`products/${name}: control ${id} is not in the registry`);
      products[c.product] = c;
    }
  }
  if (problems.length) throw new Error(`lab at ${root} has ${problems.length} problem(s):\n  ${problems.join("\n  ")}`);
  return { root, dims, questions, personas, products };
}

/** True when a persona has every value a stratum asks for. */
export function fits(persona, match) {
  return Object.entries(match).every(([d, vals]) => vals.includes(persona.values?.[d]));
}

/** The strata of a product that a persona set leaves short. An empty list means the set is covered. */
export function coverageGaps(lab, product, ids) {
  const cov = lab.products[product];
  if (!cov) return [`product ${product} has no coverage file in products/`];
  const set = ids.map((id) => lab.personas[id]);
  const gaps = [];
  ids.forEach((id, i) => { if (!set[i]) gaps.push(`persona ${id} is not in the registry`); });
  for (const id of cov.controls) if (!ids.includes(id)) gaps.push(`control ${id} is missing from the set`);
  for (const s of cov.strata) {
    const n = set.filter((p) => p && fits(p, s.match)).length;
    if (n < s.min) gaps.push(`stratum ${s.id} has ${n} persona(s), needs ${s.min}`);
  }
  return gaps;
}
