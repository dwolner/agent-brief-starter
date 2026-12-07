// Reddit thread detail over plain HTTP through agent-surf (https://github.com/dwolner/agent-surf), with no browser
// page load. reddit.js uses these and falls back to Playwright when they return null.
const { execFile } = require('child_process');

// The post id in a thread URL (/comments/<id>/), or null.
const postId = url => (url.match(/\/comments\/(\w+)/) || [])[1] || null;

// Use the live page instead when nothing came back, or when the listing says the post has
// comments but none were extracted (the 2026-12-01 failure). listingComments is undefined in
// --detail mode; the page's own count (comment_count from detail()) stands in there.
const needsFallback = (result, listingComments) => {
  const body = !!(result && result.body);
  const comments = !!(result && result.top_comments && result.top_comments.length);
  if (!body && !comments) return true;
  const expected = listingComments !== undefined ? listingComments : (result && result.comment_count);
  return !comments && expected > 0;
};

// agent-surf's own budget is 30 s plus up to two 10 s solver runs and interpreter startup.
const HTTP_TIMEOUT_MS = 55000;

// Whether to keep trying HTTP this run. Off after a block (exit 2), a timeout, or two failures
// in a row, so a slow or broken agent-surf can't eat the run's deadline thread by thread.
const httpGate = (env = process.env) => {
  let failures = 0;
  const g = {
    on: env.REDDIT_HTTP !== '0',
    record(r) {
      if (r && (r.blocked || r.timedOut)) g.on = false;
      else if (r && r.html) failures = 0;
      else if (++failures >= 2) g.on = false;
    },
  };
  return g;
};

// Run agent-surf on one thread. Resolves {html} on success, {blocked:true} on exit 2 (refused,
// rate-limited or still a bot check), {timedOut:true} when killed at timeoutMs, and null on anything
// else (missing binary, error). Never rejects.
const httpDetail = (url, timeoutMs = HTTP_TIMEOUT_MS, bin = process.env.AGENT_SURF || 'agent-surf') => new Promise(resolve => {
  const id = postId(url);
  const args = ['--html', ...(id ? ['--expect', id] : []), url];
  execFile(bin, args, { timeout: timeoutMs, maxBuffer: 8 << 20, encoding: 'utf8' }, (err, stdout) => {
    if (!err) return resolve(stdout ? { html: stdout } : null);
    if (err.killed) return resolve({ timedOut: true });
    resolve(err.code === 2 ? { blocked: true } : null);
  });
});

// Body, outbound links, top comments, and the live score and comment count from a Reddit thread
// page (shared by both paths).
const detail = page => page.evaluate(() => {
  const body = document.querySelector('shreddit-post [slot="text-body"]');
  const links = body ? [...body.querySelectorAll('a')].map(a => a.href).filter(h => !h.includes('reddit.com')) : [];
  const top_comments = [...document.querySelectorAll('shreddit-comment[depth="0"]')].slice(0, 6).map(c => ({
    score: +c.getAttribute('score') || 0,
    text: ((c.querySelector('[slot="comment"]') || {}).innerText || '').trim().slice(0, 700),
  }));
  const post = document.querySelector('shreddit-post');
  const count = post && post.getAttribute('comment-count');
  const score = post && post.getAttribute('score');
  return { body: body ? body.innerText.trim().slice(0, 4000) : '', links: [...new Set(links)].slice(0, 15), top_comments,
    ...(count !== null && count !== '' && post ? { comment_count: +count || 0 } : {}),
    ...(score !== null && score !== '' && post ? { score: +score || 0 } : {}) };
});

// Run detail() on saved HTML in a page from `ctx` (a context with JavaScript off), with every
// network request aborted.
const parseHtml = async (ctx, html, timeoutMs) => {
  const pg = await ctx.newPage();
  try {
    await pg.route('**/*', r => r.abort());
    await pg.setContent(html, { waitUntil: 'domcontentloaded', timeout: timeoutMs });
    // Reddit streams comments inside <template> elements that its own scripts unpack. Scripts are
    // off here, so unpack them in place (nested ones too) before extracting.
    await pg.evaluate(() => {
      for (let round = 0; round < 10; round++) {
        const templates = [...document.querySelectorAll('template:not([shadowrootmode])')];
        if (!templates.length) break;
        templates.forEach(t => t.replaceWith(t.content));
      }
    });
    return await detail(pg);
  } finally { await pg.close().catch(() => {}); }
};

// Merge a thread page's detail into a listing post. The page's score and comment count are live,
// so they replace the listing's (Arctic Shift's lag) and mark the post live_score. A body the
// listing already had is kept when the page gave none.
const applyDetail = (p, d) => {
  if (!d) return p;
  const { score, comment_count, ...rest } = d;
  Object.assign(p, rest, { body: rest.body || p.body || '' });
  if (score !== undefined) { p.score = score; p.live_score = true; }
  if (comment_count !== undefined) p.comments = comment_count;
  return p;
};

module.exports = { applyDetail, postId, needsFallback, httpDetail, httpGate, HTTP_TIMEOUT_MS, detail, parseHtml };
