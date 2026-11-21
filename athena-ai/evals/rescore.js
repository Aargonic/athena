// Re-score saved pass-1 answers (output/pass1-<brain>.json) with the current checks.js and
// cases, without asking the models again. Writes output/pass1-<brain>.scored.json.
//   node rescore.js
const fs = require('fs');
const path = require('path');
const yaml = require('js-yaml');
const check = require('./checks.js');

const cases = {};
for (const f of ['cases.yaml', path.join('private', 'cases.yaml')]) {
  for (const t of yaml.load(fs.readFileSync(path.join(__dirname, f), 'utf8'))) cases[t.vars.msg] = t.vars;
}
for (const brain of ['2b', '9b', '35b']) {
  const file = path.join(__dirname, 'output', `pass1-${brain}.json`);
  if (!fs.existsSync(file)) continue;
  const rows = JSON.parse(fs.readFileSync(file, 'utf8')).results.results.map((r) => {
    const vars = cases[r.vars.msg] || r.vars;
    const res = r.error && r.response?.output === undefined
      ? { pass: false, reason: `error: ${String(r.error).slice(0, 120)}` }
      : check(r.response?.output, { vars });
    return { brain, group: vars.group, msg: vars.msg, pass: res.pass, reason: res.reason,
             output: r.response?.output, latencyMs: r.latencyMs };
  });
  fs.writeFileSync(path.join(__dirname, 'output', `pass1-${brain}.scored.json`), JSON.stringify(rows, null, 1));
  console.log(brain, rows.filter((x) => x.pass).length, '/', rows.length);
}
