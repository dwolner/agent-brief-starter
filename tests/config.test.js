const test = require('node:test');
const assert = require('node:assert');
const path = require('node:path');
const { loadConfig, redditSettings } = require(path.join(__dirname, '..', 'scripts', 'config.js'));

const SUBS = ['ClaudeCode', 'ClaudeAI', 'mcp', 'cursor', 'codex', 'LocalLLaMA', 'AI_Agents', 'vibecoding',
  'PromptEngineering', 'BestGitHubRepos'];

test('defaults come from shipped config', () => {
  const s = redditSettings({}, loadConfig());
  assert.deepStrictEqual(s, { subs: SUBS, perSub: 12, detail: 20, window: 'day' });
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
