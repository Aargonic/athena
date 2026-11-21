// Builds Athena's real request for one test message: her current system prompt and tools
// (captured with bench/capture_request.py, then shaped by the router's cache_friendly(), as
// the router does in real use), plus the message with its time stamp.
// The prompt lives in private/ (git-ignored): it holds your profile and memory.
const fs = require('fs');
const path = require('path');

const dir = path.join(__dirname, 'private');
const system = fs.readFileSync(path.join(dir, 'system.txt'), 'utf8');
const { stamp } = JSON.parse(fs.readFileSync(path.join(dir, 'meta.json'), 'utf8'));

module.exports = function athenaPrompt({ vars }) {
  return JSON.stringify([
    { role: 'system', content: system },
    { role: 'user', content: `${stamp} ${vars.msg}` },
  ]);
};
