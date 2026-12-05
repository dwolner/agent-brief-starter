// Fallback listing from Arctic Shift (https://arctic-shift.photon-reddit.com), a public Reddit
// archive, for subreddits whose reddit.com page gives no posts. No key, and nothing is sent to
// reddit.com. Scores and comment counts are captured soon after posting, so they lag.
const API = 'https://arctic-shift.photon-reddit.com/api/posts/search';
const WINDOW_SECONDS = { hour: 3600, day: 86400, week: 604800, month: 2592000 };
const GONE = new Set(['[removed]', '[deleted]']);

// Arctic Shift posts -> the shape reddit.js's listing produces, top perSub by score.
const arcticPosts = (data, sub, perSub) => (data || [])
  .filter(p => p && p.title && p.permalink && !GONE.has(p.selftext) && !GONE.has(p.author))
  .sort((a, b) => (b.score || 0) - (a.score || 0))
  .slice(0, perSub)
  .map(p => ({
    title: p.title,
    score: p.score || 0,
    comments: p.num_comments || 0,
    permalink: p.permalink,
    created: new Date(p.created_utc * 1000).toISOString(),
    author: p.author,
    flair: p.link_flair_text || null,
    link: p.is_self ? null : p.url,
    type: p.is_self ? 'text' : 'link',
    body: p.is_self ? String(p.selftext || '').trim().slice(0, 4000) : '',
    via: 'arctic-shift',
  }));

// Fetch the window's posts for one subreddit. Resolves [] on any failure; never rejects.
const arcticListing = async (sub, window, perSub, fetchFn = fetch, nowMs = Date.now()) => {
  const after = Math.floor(nowMs / 1000) - (WINDOW_SECONDS[window] || WINDOW_SECONDS.day);
  try {
    const res = await fetchFn(`${API}?subreddit=${encodeURIComponent(sub)}&after=${after}&limit=100`, { signal: AbortSignal.timeout(20000) });
    if (!res.ok) return [];
    const body = await res.json();
    return arcticPosts(body && body.data, sub, perSub);
  } catch { return []; }
};

module.exports = { arcticPosts, arcticListing };
