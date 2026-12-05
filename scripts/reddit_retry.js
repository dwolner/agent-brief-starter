// Retry and emptiness checks for reddit.js, kept free of Playwright so tests can load them.

// A subreddit page that yields no posts is a bot check or a feed that didn't load, never a
// quiet success (2026-12-05: 10 of 11 subreddits came back empty with "0 errors").
const requirePosts = count => {
  if (!count) throw new Error('no posts on the page (bot check or empty feed)');
};

// Run fn again once, on a fresh page, after a navigation race, a crashed tab or an empty feed.
const retryOnce = async (fn, pauseMs = 3000) => {
  try { return await fn(); } catch (e) {
    if (!/context was destroyed|navigation|crash|no posts on the page/i.test(e.message)) throw e;
    await new Promise(r => setTimeout(r, pauseMs));
    return fn();
  }
};

module.exports = { retryOnce, requirePosts };
