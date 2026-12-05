const test = require('node:test');
const assert = require('node:assert');
const path = require('node:path');
const { retryOnce, requirePosts } = require(path.join(__dirname, '..', 'scripts', 'reddit_retry.js'));

const failing = (...messages) => { let n = 0; return async () => { n++; if (messages.length) throw new Error(messages.shift()); return n; }; };

test('requirePosts throws on an empty feed', () => {
  assert.throws(() => requirePosts(0), /no posts on the page/);
  assert.doesNotThrow(() => requirePosts(3));
});

test('retryOnce retries an empty feed once', async () => {
  assert.strictEqual(await retryOnce(failing('no posts on the page (bot check or empty feed)'), 0), 2);
});

test('retryOnce retries a navigation error once', async () => {
  assert.strictEqual(await retryOnce(failing('Execution context was destroyed'), 0), 2);
});

test('retryOnce gives up after the second failure', async () => {
  await assert.rejects(retryOnce(failing('no posts on the page', 'no posts on the page'), 0), /no posts/);
});

test('retryOnce does not retry other errors', async () => {
  await assert.rejects(retryOnce(failing('timed out after 80s'), 0), /timed out/);
});
