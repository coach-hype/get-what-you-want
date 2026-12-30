#!/usr/bin/env node
// What this is: a stand-in for the Jev judge, for tests only. It answers every question the same simple way.
// Why it exists: the panel runner's counting can be tested without a network call or a cost.
// How to use it: pass it as the judge, such as --judge "node test-support/fake-jev.mjs".
// Next step: a real run uses the command in customer-lab.config.json.
let input = "";
process.stdin.on("data", (d) => (input += d));
process.stdin.on("end", () => {
  const { state, questions } = JSON.parse(input);
  const text = String(state.stimulus || "");
  const answers = {};
  for (const q of questions) {
    if (q.type === "noul") answers[q.id] = { noul: text.startsWith("Welcome") ? 0.1 : Math.min(0.9, 0.3 + text.length / 100) };
    else {
      const keys = Object.keys(q.criteria);
      answers[q.id] = { probabilities: Object.fromEntries(keys.map((k, i) => [k, i === 0 ? 0.6 : 0.4 / (keys.length - 1)])) };
    }
  }
  process.stdout.write(JSON.stringify({ answers, model: "fake-jev", input_tokens: 100 }));
});
