// Read brief.config.json (see scripts/config.py). AGENT_BRIEF_ROOT overrides the repo root.
const fs = require('fs');
const path = require('path');

const ROOT = process.env.AGENT_BRIEF_ROOT || path.join(__dirname, '..');

function loadConfig(file = path.join(ROOT, 'brief.config.json')) {
  return JSON.parse(fs.readFileSync(file, 'utf8'));
}

// Environment variables override the config, so one-off runs stay easy: SUBS="a,b" node scripts/reddit.js
function redditSettings(env, cfg) {
  const r = (cfg.sources && cfg.sources.reddit) || {};
  const subs = env.SUBS ? env.SUBS.split(',').map(s => s.trim()).filter(Boolean) : (r.subs || []);
  return {
    subs,
    perSub: +(env.PER_SUB || r.per_sub || 12),
    detail: +(env.DETAIL || r.detail || 20),
    window: env.WINDOW || r.window || 'day',
  };
}

module.exports = { ROOT, loadConfig, redditSettings };
