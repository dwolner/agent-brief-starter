const test = require('node:test');
const assert = require('node:assert');
const path = require('node:path');
const { arcticPosts, arcticListing } = require(path.join(__dirname, '..', 'scripts', 'reddit_arctic.js'));

const post = (o = {}) => ({ id: 'a1', title: 'A post', score: 5, num_comments: 2, created_utc: 1796485048, author: 'someone',
  permalink: '/r/mcp/comments/a1/a_post/', url: 'https://www.reddit.com/r/mcp/comments/a1/a_post/', link_flair_text: 'Tool',
  is_self: true, selftext: 'The body', ...o });

test('arcticPosts maps fields to the listing shape', () => {
  assert.deepStrictEqual(arcticPosts([post()], 'mcp', 12), [{
    title: 'A post', score: 5, comments: 2, permalink: '/r/mcp/comments/a1/a_post/', created: new Date(1796485048000).toISOString(),
    author: 'someone', flair: 'Tool', link: null, type: 'text', body: 'The body', via: 'arctic-shift',
  }]);
});

test('arcticPosts: link posts keep their url and have no body', () => {
  const [p] = arcticPosts([post({ is_self: false, url: 'https://github.com/x/y', selftext: '' })], 'mcp', 12);
  assert.strictEqual(p.link, 'https://github.com/x/y');
  assert.strictEqual(p.type, 'link');
  assert.strictEqual(p.body, '');
});

test('arcticPosts sorts by score and keeps perSub', () => {
  const got = arcticPosts([post({ id: 'a', score: 1, permalink: '/a' }), post({ id: 'b', score: 9, permalink: '/b' }), post({ id: 'c', score: 4, permalink: '/c' })], 'mcp', 2);
  assert.deepStrictEqual(got.map(p => p.permalink), ['/b', '/c']);
});

test('arcticPosts drops removed and deleted posts', () => {
  const got = arcticPosts([post({ selftext: '[removed]', permalink: '/r' }), post({ author: '[deleted]', selftext: '[deleted]', permalink: '/d' }), post({ permalink: '/ok' })], 'mcp', 12);
  assert.deepStrictEqual(got.map(p => p.permalink), ['/ok']);
});

test('arcticListing asks for the window and returns posts', async () => {
  let asked = '';
  const fake = async url => { asked = url; return { ok: true, json: async () => ({ data: [post()] }) }; };
  const now = 1796500000000;
  const got = await arcticListing('mcp', 'day', 12, fake, now);
  assert.match(asked, /^https:\/\/arctic-shift\.photon-reddit\.com\/api\/posts\/search\?subreddit=mcp&after=1796413600&limit=100$/);
  assert.strictEqual(got.length, 1);
  await arcticListing('mcp', 'week', 12, fake, now);
  assert.match(asked, /after=1795895200&/);
});

test('arcticListing returns [] on an error or bad response, after two retries', async () => {
  let calls = 0;
  const count = f => async (...a) => { calls++; return f(...a); };
  assert.deepStrictEqual(await arcticListing('mcp', 'day', 12, count(async () => { throw new Error('offline'); }), undefined, 0), []);
  assert.strictEqual(calls, 3);
  assert.deepStrictEqual(await arcticListing('mcp', 'day', 12, async () => ({ ok: false, json: async () => ({}) }), undefined, 0), []);
  assert.deepStrictEqual(await arcticListing('mcp', 'day', 12, async () => ({ ok: true, json: async () => ({ data: null, error: 'x' }) }), undefined, 0), []);
});

// Big subreddits sometimes get HTTP 422 "Timeout. Maybe slow down a bit"; the same query
// seconds later works (seen 2026-12-07 on r/ClaudeAI).
test('arcticListing retries once after a 422', async () => {
  let calls = 0;
  const fake = async () => (++calls === 1
    ? { ok: false, status: 422, json: async () => ({ error: 'Timeout. Maybe slow down a bit' }) }
    : { ok: true, json: async () => ({ data: [post()] }) });
  const got = await arcticListing('ClaudeAI', 'day', 12, fake, undefined, 0);
  assert.strictEqual(calls, 2);
  assert.strictEqual(got.length, 1);
});
