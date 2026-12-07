#!/usr/bin/env node
// Pull the day's posts (plus body, top comments and live score for the leaders) from a set of
// subreddits. The listing comes from Arctic Shift, a public archive, because reddit.com blocks
// headless browsers (since 2026-12-06); the browser listing is only a fallback. Thread detail
// goes over plain HTTP through agent-surf, with the browser as fallback. Low volume: one archive
// query per subreddit plus one page per detailed post, with a pause between each.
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
// Thread detail over plain HTTP via agent-surf when it's installed; Playwright otherwise.
const { needsFallback, httpDetail, httpGate, detail, parseHtml, applyDetail } = require(path.join(__dirname, 'reddit_http.js'));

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

const { retryOnce, requirePosts } = require(path.join(__dirname, 'reddit_retry.js'));
const { arcticListing } = require(path.join(__dirname, 'reddit_arctic.js'));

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

  // Thread detail: try agent-surf's HTML first, parsed with the same detail() extractor in a page
  // with JavaScript off and no network, then fall back to loading the live page.
  // REDDIT_HTTP=0 turns the HTTP path off; a block, a timeout or two failures in a row turn it off for the rest of the run.
  const gate = httpGate();
  let staticCtx = null;
  const browserDetail = url => withTimeout(retryOnce(async () => { const pg = await fresh(); await load(pg, url); await sleep(1500); return detail(pg); }), STEP_MS * 2, 'detail');
  const detailFor = async (url, listingComments) => {
    if (gate.on) {
      const r = await httpDetail(url);
      gate.record(r);
      if (done) throw new Error('deadline reached');
      if (!gate.on) log(`detail http off for the rest of the run (${r && r.blocked ? 'blocked' : r && r.timedOut ? 'timed out' : 'failed twice'})`);
      if (r && r.html) {
        try {
          staticCtx = staticCtx || await browser.newContext({ javaScriptEnabled: false });
          const got = await withTimeout(parseHtml(staticCtx, r.html, STEP_MS), STEP_MS, 'detail http');
          if (!needsFallback(got, listingComments)) { log('detail http'); return { result: got, via: 'http' }; }
          log('detail http incomplete, trying browser');
        } catch (e) { log('detail http parse failed:', e.message.split('\n')[0]); }
      }
    }
    log('detail browser');
    return { result: await browserDetail(url), via: 'browser' };
  };
  const pauseAfter = via => sleep(via === 'http' ? 1000 : 2000);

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
      let via = 'browser';
      try {
        const d = await detailFor(url, undefined);
        via = d.via;
        out.push({ url, ...d.result });
      } catch (e) { out.push({ url, error: e.message }); }
      await pauseAfter(via);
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

  // Browser listing, used only when Arctic Shift has nothing for a subreddit. reddit.com shows
  // headless Chromium a block page, so one failure turns it off for the rest of the run.
  let browserListing = process.env.REDDIT_BROWSER_LISTING !== '0';
  const browserList = async sub => {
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
      requirePosts(byLink.size);
    }), STEP_MS * 2, sub);
    return [...byLink.values()].sort((a, b) => b.score - a.score).slice(0, PER_SUB);
  };
  const add = (sub, list) => list.forEach(p => posts.push({
    source: 'reddit', subreddit: sub, id: `rd:${p.permalink}`, url: `https://www.reddit.com${p.permalink}`, ...p,
  }));

  for (const sub of SUBS) {
    if (done) return;
    log('sub', sub);
    const archived = await arcticListing(sub, WINDOW, PER_SUB);
    if (archived.length) { add(sub, archived); log('arctic', sub, archived.length); await sleep(1000); continue; }
    if (!browserListing) { errors.push(`${sub}: Arctic Shift returned nothing; browser listing is off for this run`); log('error', sub, 'no posts'); continue; }
    try {
      add(sub, await browserList(sub));
      log('browser', sub);
    } catch (e) {
      browserListing = false;
      errors.push(`${sub}: Arctic Shift returned nothing, and the browser listing failed (${e.message.split('\n')[0]}); browser listing is off for this run`);
      log('error', sub, e.message.split('\n')[0]);
    }
    await sleep(2000);
  }

  // Detail pass: body + top comments for the most-engaged posts (score + 2x comments).
  const ranked = [...posts].sort((a, b) => (b.score + 2 * b.comments) - (a.score + 2 * a.comments));
  for (const p of ranked.slice(0, DETAIL)) {
    if (done) return;
    log('detail', p.url.replace('https://www.reddit.com', ''));
    let via = 'browser';
    try {
      const d = await detailFor(p.url, p.comments);
      via = d.via;
      // Live score and comment count replace Arctic Shift's; an archived body is kept if the page gave none.
      applyDetail(p, d.result);
    } catch (e) { errors.push(`detail ${p.url}: ${e.message}`); log('error', 'detail', e.message.split('\n')[0]); }
    await pauseAfter(via);
  }

  log(`done: ${posts.length} posts, ${errors.length} errors`);
  finish(payload());
})();
