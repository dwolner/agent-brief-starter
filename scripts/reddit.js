#!/usr/bin/env node
// Pull top-of-day posts (plus body + top comments for the leaders) from a set of
// subreddits using a headless browser. Low volume: ~1 page load per
// subreddit plus one per detailed post, with a pause between loads.
//
// Usage: NODE_PATH=$(npm root -g) node scripts/reddit.js > raw/reddit-YYYY-MM-DD.json
//   env SUBS="ClaudeCode,ClaudeAI"  PER_SUB=12  DETAIL=20  WINDOW=day
const { chromium } = require('playwright');

const path = require('path');
const { loadConfig, redditSettings } = require(path.join(__dirname, 'config.js'));
// Subreddits and limits live in brief.config.json (sources.reddit); env vars override for one-off runs.
const { subs: SUBS, perSub: PER_SUB, detail: DETAIL, window: WINDOW } = redditSettings(process.env, loadConfig());
const UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36';
const sleep = ms => new Promise(r => setTimeout(r, ms));

// Reddit can navigate again after domcontentloaded: a js_challenge redirect, or a
// redirect to the subreddit's canonical casing (r/bestgithubrepos -> r/BestGitHubRepos).
// Reading the page mid-redirect throws "Execution context was destroyed", so wait until
// the main frame has been quiet for 2s (max 20s) before touching the DOM.
async function load(page, url) {
  let last = Date.now();
  const onNav = f => { if (f === page.mainFrame()) last = Date.now(); };
  page.on('framenavigated', onNav);
  try {
    await page.goto(url, { timeout: 45000, waitUntil: 'domcontentloaded' });
    const start = Date.now();
    while (Date.now() - last < 2000 && Date.now() - start < 20000) await sleep(250);
    await page.waitForLoadState('domcontentloaded');
  } finally { page.off('framenavigated', onNav); }
}

const retryOnce = async fn => {
  try { return await fn(); } catch (e) {
    if (!/context was destroyed|navigation|crash/i.test(e.message)) throw e;
    await sleep(3000);
    return fn();
  }
};

const harvest = page => page.$$eval('shreddit-post', els => els.map(e => ({
  title: e.getAttribute('post-title'),
  score: +e.getAttribute('score') || 0,
  comments: +e.getAttribute('comment-count') || 0,
  permalink: e.getAttribute('permalink'),
  created: e.getAttribute('created-timestamp'),
  author: e.getAttribute('author'),
  flair: (e.querySelector('shreddit-post-flair') || {}).innerText || null,
  link: e.getAttribute('content-href'),
  type: e.getAttribute('post-type'),
})));

const detail = page => page.evaluate(() => {
  const body = document.querySelector('shreddit-post [slot="text-body"]');
  const links = body ? [...body.querySelectorAll('a')].map(a => a.href).filter(h => !h.includes('reddit.com')) : [];
  const top_comments = [...document.querySelectorAll('shreddit-comment[depth="0"]')].slice(0, 6).map(c => ({
    score: +c.getAttribute('score') || 0,
    text: ((c.querySelector('[slot="comment"]') || {}).innerText || '').trim().slice(0, 700),
  }));
  return { body: body ? body.innerText.trim().slice(0, 4000) : '', links: [...new Set(links)].slice(0, 15), top_comments };
});

// Hard ceiling on any single page step. Playwright's evaluate/$$eval have no timeout of
// their own, so a hung renderer used to stall the whole run with nothing written.
const STEP_MS = 40000;
// Whole-run deadline: write whatever has been collected and exit 0, so the brief gets
// partial Reddit rather than none. Default 9 min.
const DEADLINE_MS = +(process.env.DEADLINE_MS || 540000);
const withTimeout = (promise, ms, label) => Promise.race([
  promise,
  new Promise((_, rej) => setTimeout(() => rej(new Error(`${label}: timed out after ${ms / 1000}s`)), ms).unref()),
]);
const T0 = Date.now();
const log = (...a) => console.error(`[reddit ${((Date.now() - T0) / 1000).toFixed(0)}s]`, ...a);

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ userAgent: UA });
  // Images, video and fonts are never read, and launch-day threads full of video were
  // enough to crash the renderer (Nov 10). Scripts and XHR stay: the feed and the
  // js_challenge need them.
  await context.route('**/*', r => ['image', 'media', 'font'].includes(r.request().resourceType()) ? r.abort() : r.continue());

  // One tab per page load: a crashed or hung tab is dropped instead of failing every
  // load after it ("Page crashed" x16 on Nov 10).
  let page = null;
  const fresh = async () => {
    if (page) await withTimeout(page.close(), 5000, 'close').catch(() => {});
    page = await context.newPage();
    return page;
  };

  let done = false;
  const finish = (payload) => {
    if (done) return;
    done = true;
    process.stdout.write(JSON.stringify(payload, null, 1));
    browser.close().catch(() => {}).finally(() => process.exit(0));
    setTimeout(() => process.exit(0), 5000).unref();
  };

  // Detail-only mode: node scripts/reddit.js --detail <post-url> [<post-url> ...]
  if (process.argv[2] === '--detail') {
    const out = [];
    setTimeout(() => { log('deadline reached, writing partial output'); finish(out); }, DEADLINE_MS).unref();
    for (const url of process.argv.slice(3)) {
      log('detail', url);
      try {
        out.push({ url, ...(await withTimeout(retryOnce(async () => { const pg = await fresh(); await load(pg, url); await sleep(1500); return detail(pg); }), STEP_MS * 2, 'detail')) });
      } catch (e) { out.push({ url, error: e.message }); }
      await sleep(2000);
    }
    return finish(out);
  }

  const posts = [];
  const errors = [];
  const payload = () => ({ collected_at: new Date().toISOString(), window: WINDOW, errors, posts });
  setTimeout(() => {
    errors.push(`deadline: stopped after ${DEADLINE_MS / 1000}s, output is partial`);
    log('deadline reached, writing partial output');
    finish(payload());
  }, DEADLINE_MS).unref();

  for (const sub of SUBS) {
    log('sub', sub);
    try {
      // The feed is virtualized: server-rendered top posts are swapped out on
      // scroll, so harvest after every scroll and merge by permalink.
      const byLink = new Map();
      await withTimeout(retryOnce(async () => {
        const pg = await fresh();
        await load(pg, `https://www.reddit.com/r/${sub}/top/?t=${WINDOW}`);
        await sleep(1500);
        for (let i = 0; i < 4; i++) {
          (await harvest(pg)).forEach(p => p.permalink && byLink.set(p.permalink, p));
          await pg.mouse.wheel(0, 4000); await sleep(1200);
        }
      }), STEP_MS * 2, sub);
      [...byLink.values()].sort((a, b) => b.score - a.score).slice(0, PER_SUB).forEach(p => posts.push({
        source: 'reddit', subreddit: sub, id: `rd:${p.permalink}`, url: `https://www.reddit.com${p.permalink}`, ...p,
      }));
    } catch (e) { errors.push(`${sub}: ${e.message}`); log('error', sub, e.message.split('\n')[0]); }
    await sleep(2000);
  }

  // Detail pass: body + top comments for the most-engaged posts (score + 2x comments).
  const ranked = [...posts].sort((a, b) => (b.score + 2 * b.comments) - (a.score + 2 * a.comments));
  for (const p of ranked.slice(0, DETAIL)) {
    if (done) return;
    log('detail', p.url.replace('https://www.reddit.com', ''));
    try {
      Object.assign(p, await withTimeout(retryOnce(async () => { const pg = await fresh(); await load(pg, p.url); await sleep(1500); return detail(pg); }), STEP_MS * 2, 'detail'));
    } catch (e) { errors.push(`detail ${p.url}: ${e.message}`); log('error', 'detail', e.message.split('\n')[0]); }
    await sleep(2000);
  }

  log(`done: ${posts.length} posts, ${errors.length} errors`);
  finish(payload());
})();
