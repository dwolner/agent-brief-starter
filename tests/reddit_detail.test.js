const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { needsFallback, httpDetail, postId, httpGate, HTTP_TIMEOUT_MS } = require(path.join(__dirname, '..', 'scripts', 'reddit_http.js'));

const URL = 'https://www.reddit.com/r/ClaudeCode/comments/1yb2j3z/some_title/';

// A fake agent-surf: prints its arguments to a file and exits with the given code.
function stub(code, stdout = '') {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'wf-stub-'));
  const bin = path.join(dir, 'agent-surf');
  fs.writeFileSync(bin, `#!/bin/bash\necho "$@" > "${dir}/args"\nprintf '%s' '${stdout}'\nexit ${code}\n`);
  fs.chmodSync(bin, 0o755);
  return { bin, args: () => fs.readFileSync(path.join(dir, 'args'), 'utf8').trim() };
}

test('needsFallback: nothing extracted', () => {
  assert.strictEqual(needsFallback({ body: '', top_comments: [] }, undefined), true);
});

test('needsFallback: listing says comments, none extracted (the 2026-12-01 case)', () => {
  assert.strictEqual(needsFallback({ body: 'x', top_comments: [] }, 12), true);
});

test('needsFallback: body and no comments on a post with none', () => {
  assert.strictEqual(needsFallback({ body: 'x', top_comments: [] }, 0), false);
});

test('needsFallback: comments without a body (link post)', () => {
  assert.strictEqual(needsFallback({ body: '', top_comments: [{}] }, undefined), false);
});

test('needsFallback: body, unknown comment count (--detail mode)', () => {
  assert.strictEqual(needsFallback({ body: 'x', top_comments: [] }, undefined), false);
});

test('needsFallback: --detail mode uses the page\'s own comment count', () => {
  assert.strictEqual(needsFallback({ body: 'x', top_comments: [], comment_count: 5 }, undefined), true);
  assert.strictEqual(needsFallback({ body: 'x', top_comments: [], comment_count: 0 }, undefined), false);
});

test('timeout covers the fetcher\'s own 30 s budget plus two 10 s solver runs', () => {
  assert.ok(HTTP_TIMEOUT_MS >= 55000, HTTP_TIMEOUT_MS);
});

test('httpGate: a block turns HTTP off', () => {
  const g = httpGate(); g.record({ blocked: true }); assert.strictEqual(g.on, false);
});

test('httpGate: a timeout turns HTTP off', () => {
  const g = httpGate(); g.record({ timedOut: true }); assert.strictEqual(g.on, false);
});

test('httpGate: two failures in a row turn HTTP off', () => {
  const g = httpGate(); g.record(null); assert.strictEqual(g.on, true); g.record(null); assert.strictEqual(g.on, false);
});

test('httpGate: a success resets the failure count', () => {
  const g = httpGate(); g.record(null); g.record({ html: 'x' }); g.record(null); assert.strictEqual(g.on, true);
});

test('httpGate: REDDIT_HTTP=0 starts off', () => {
  assert.strictEqual(httpGate({ REDDIT_HTTP: '0' }).on, false);
});

test('postId reads the id from a thread url', () => {
  assert.strictEqual(postId(URL), '1yb2j3z');
  assert.strictEqual(postId('https://www.reddit.com/r/x/'), null);
});

test('httpDetail: exit 0 returns the html and passes --html and --expect', async () => {
  const s = stub(0, '<html>ok</html>');
  assert.deepStrictEqual(await httpDetail(URL, 5000, s.bin), { html: '<html>ok</html>' });
  assert.strictEqual(s.args(), `--html --expect 1yb2j3z ${URL}`);
});

test('fallback on agent-surf failure: exit 1 is null', async () => {
  assert.strictEqual(await httpDetail(URL, 5000, stub(1).bin), null);
});

test('fallback on agent-surf failure: exit 3 is null', async () => {
  assert.strictEqual(await httpDetail(URL, 5000, stub(3).bin), null);
});

test('blocked: exit 2 is {blocked:true}', async () => {
  assert.deepStrictEqual(await httpDetail(URL, 5000, stub(2).bin), { blocked: true });
});

test('missing binary is null', async () => {
  assert.strictEqual(await httpDetail(URL, 5000, '/nonexistent/agent-surf'), null);
});

test('timeout is {timedOut:true}', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'wf-stub-'));
  const bin = path.join(dir, 'agent-surf');
  fs.writeFileSync(bin, '#!/bin/bash\nsleep 5\n'); fs.chmodSync(bin, 0o755);
  assert.deepStrictEqual(await httpDetail(URL, 300, bin), { timedOut: true });
});

// Extraction runs in a real (headless) browser page. Skipped when Playwright isn't installed.
let chromium = null;
try { chromium = require(path.join(require('child_process').execSync('npm root -g', { encoding: 'utf8' }).trim(), 'playwright')).chromium; } catch { /* skip */ }

// Reddit streams comments inside <template> elements that its own scripts unpack (seen 2026-12-04).
const STREAMED = `<html><body>
<shreddit-post comment-count="2" score="42"><div slot="text-body"><p>The post body. <a href="https://github.com/x/y">repo</a></p></div></shreddit-post>
<template><shreddit-comment depth="0" score="12"><div slot="comment"><p>First top comment</p></div>
  <template><shreddit-comment depth="1" score="3"><div slot="comment"><p>A reply</p></div></shreddit-comment></template>
</shreddit-comment></template>
<template><shreddit-comment depth="0" score="5"><div slot="comment"><p>Second top comment</p></div></shreddit-comment></template>
<script>document.body.innerHTML = 'scripts must not run'</script>
</body></html>`;

test('parseHtml extracts body and comments streamed inside templates', { skip: !chromium && 'playwright not installed' }, async () => {
  const { parseHtml } = require(path.join(__dirname, '..', 'scripts', 'reddit_http.js'));
  const browser = await chromium.launch();
  try {
    const ctx = await browser.newContext({ javaScriptEnabled: false });
    const d = await parseHtml(ctx, STREAMED, 10000);
    assert.match(d.body, /The post body/);
    assert.strictEqual(d.comment_count, 2);
    assert.strictEqual(d.score, 42);
    assert.deepStrictEqual(d.links, ['https://github.com/x/y']);
    assert.deepStrictEqual(d.top_comments.map(c => [c.score, c.text]), [[12, 'First top comment'], [5, 'Second top comment']]);
  } finally { await browser.close(); }
});

const { applyDetail } = require(path.join(__dirname, '..', 'scripts', 'reddit_http.js'));

test('applyDetail: live score and comment count replace Arctic Shift\'s', () => {
  const p = { score: 3, comments: 1, body: 'archived body', via: 'arctic-shift' };
  applyDetail(p, { body: 'live body', links: [], top_comments: [{ score: 2, text: 'c' }], score: 40, comment_count: 9 });
  assert.deepStrictEqual([p.score, p.comments, p.live_score, p.body, p.via], [40, 9, true, 'live body', 'arctic-shift']);
});

test('applyDetail: keeps an archived body and numbers when the page gave none', () => {
  const p = { score: 3, comments: 1, body: 'archived body', via: 'arctic-shift' };
  applyDetail(p, { body: '', links: [], top_comments: [] });
  assert.deepStrictEqual([p.score, p.comments, p.live_score, p.body], [3, 1, undefined, 'archived body']);
});
