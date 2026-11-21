// Builds Athena's real request for one test message: her current system prompt and tools
// (captured with bench/capture_request.py), any earlier turns (vars.history, a JSON list of
// messages), and the message.
//  - Through the real router (run.ps1 -ViaRouter sets ATHENA_RAW_PROMPT=1): exactly what
//    OpenJarvis sends (clock in the system prompt); the router reshapes it as in real use.
//  - Straight to Ollama: already reshaped the way the router would (system.txt, stamps).
// The prompt lives in private/ (git-ignored): it holds your profile and memory.
const fs = require('fs');
const path = require('path');

const dir = path.join(__dirname, 'private');
const raw = process.env.ATHENA_RAW_PROMPT === '1';
const system = fs.readFileSync(path.join(dir, raw ? 'system-raw.txt' : 'system.txt'), 'utf8');
const { stamp } = JSON.parse(fs.readFileSync(path.join(dir, 'meta.json'), 'utf8'));
const withStamp = (text) => (raw ? text : `${stamp} ${text}`);

module.exports = function athenaPrompt({ vars }) {
  const history = vars.history ? JSON.parse(vars.history) : [];
  const turns = history.map((m) => (m.role === 'user' ? { ...m, content: withStamp(m.content) } : m));
  return JSON.stringify([
    { role: 'system', content: system },
    ...turns,
    { role: 'user', content: withStamp(vars.msg) },
  ]);
};
