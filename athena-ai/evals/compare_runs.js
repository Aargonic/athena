// Score two saved eval runs with the current checks.js and compare them side by side:
// pass rate per group ("undecided" tries left out, as in analyse.py) and time per answer.
//   node compare_runs.js output/pass1-35b.json output/nuc64-35b.json
// Prints numbers only (no message text), so the output is safe to paste into docs.
const fs = require('fs');
const path = require('path');
const yaml = require('js-yaml');
const check = require('./checks.js');

const cases = {};
for (const f of ['cases.yaml', path.join('private', 'cases.yaml')]) {
  for (const t of yaml.load(fs.readFileSync(path.join(__dirname, f), 'utf8'))) cases[t.vars.msg] = t.vars;
}

function score(file) {
  const rows = JSON.parse(fs.readFileSync(path.resolve(__dirname, file), 'utf8')).results.results;
  const groups = {};
  const lat = [];
  for (const r of rows) {
    const vars = cases[r.vars.msg] || r.vars;
    const res = r.error && r.response?.output === undefined
      ? { pass: false, reason: 'error' }
      : check(r.response?.output, { vars });
    const kind = res.pass ? 'pass' : (String(res.reason).startsWith('undecided') ? 'undecided' : 'fail');
    for (const g of [vars.group, 'ALL']) {
      groups[g] ??= { pass: 0, fail: 0, undecided: 0 };
      groups[g][kind] += 1;
    }
    if (r.latencyMs) lat.push(r.latencyMs / 1000);
  }
  lat.sort((a, b) => a - b);
  const q = (p) => lat.length ? lat[Math.min(lat.length - 1, Math.floor(p * lat.length))].toFixed(1) : '-';
  return { groups, n: rows.length, median: q(0.5), p90: q(0.9), max: q(1) };
}

const runs = process.argv.slice(2).map((f) => ({ f, ...score(f) }));
const allGroups = [...new Set(runs.flatMap((r) => Object.keys(r.groups)))].sort((a, b) => (a === 'ALL') - (b === 'ALL'));
const pct = (c) => (c && c.pass + c.fail ? `${Math.round((100 * c.pass) / (c.pass + c.fail))}%` : '-');
console.log(`| group | ${runs.map((r) => path.basename(r.f, '.json')).join(' | ')} |`);
console.log(`|---|${runs.map(() => '---').join('|')}|`);
for (const g of allGroups) {
  console.log(`| ${g} | ${runs.map((r) => {
    const c = r.groups[g];
    return c ? `${pct(c)} (${c.pass}/${c.pass + c.fail}${c.undecided ? `, ${c.undecided} undecided` : ''})` : '-';
  }).join(' | ')} |`);
}
console.log(`| tries | ${runs.map((r) => r.n).join(' | ')} |`);
console.log(`| seconds per answer: median / p90 / max | ${runs.map((r) => `${r.median} / ${r.p90} / ${r.max}`).join(' | ')} |`);
