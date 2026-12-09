const test = require('node:test');
const assert = require('node:assert');
const path = require('node:path');
const { loadConfig, redditSettings } = require(path.join(__dirname, '..', 'scripts', 'config.js'));

const SUBS = ['ClaudeCode', 'ClaudeAI', 'mcp', 'cursor', 'codex', 'LocalLLaMA', 'AI_Agents', 'vibecoding',
  'PromptEngineering', 'BestGitHubRepos', 'ClaudeSkills'];

test('defaults come from shipped config', () => {
  const s = redditSettings({}, loadConfig());
  // The Sunday review may add or drop subreddits, so check shape and that most originals remain.
  assert.ok(Array.isArray(s.subs) && s.subs.length && s.subs.every((x) => typeof x === 'string' && x.trim()));
  assert.ok(s.subs.filter((x) => SUBS.includes(x)).length >= SUBS.length / 2, s.subs.join(','));
  assert.deepStrictEqual({ ...s, subs: undefined }, { subs: undefined, perSub: 12, detail: 20, window: 'day' });
});

test('env overrides config', () => {
  const s = redditSettings({ SUBS: 'a,b', PER_SUB: '3', DETAIL: '1', WINDOW: 'week' }, loadConfig());
  assert.deepStrictEqual(s, { subs: ['a', 'b'], perSub: 3, detail: 1, window: 'week' });
});

test('empty config subs gives empty list', () => {
  const cfg = loadConfig();
  cfg.sources.reddit.subs = [];
  assert.deepStrictEqual(redditSettings({}, cfg).subs, []);
});
