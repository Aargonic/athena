// Per-case results of the step D replays (output/replays-<brain>.json), re-scored with the
// current checks.js.   node replays_report.js
const fs = require('fs');
const yaml = require('js-yaml');
const check = require('./checks.js');
const cases = {};
for (const t of yaml.load(fs.readFileSync('replays.yaml', 'utf8'))) cases[t.vars.group] = t.vars;
for (const b of ['9b', '35b']) {
  const f = `output/replays-${b}.json`;
  if (!fs.existsSync(f)) continue;
  const g = {};
  for (const r of JSON.parse(fs.readFileSync(f, 'utf8')).results.results) {
    const v = cases[r.vars.group];
    const res = check(r.response?.output, { vars: v });
    const x = (g[v.group] = g[v.group] || { pass: 0, n: 0, why: {} });
    x.n++;
    if (res.pass) x.pass++;
    else { const k = res.reason.replace(/made-up folder.*/, 'made-up folder').slice(0, 90); x.why[k] = (x.why[k] || 0) + 1; }
  }
  for (const [k, x] of Object.entries(g)) console.log(`${b}\t${k}\t${x.pass}/${x.n}\t${JSON.stringify(x.why)}`);
}
