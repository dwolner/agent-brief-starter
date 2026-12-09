# Agent Brief starter

A daily, curated brief of the most useful Claude Code and AI-coding posts: tips, OSS tools, token savers, workflow patterns and build ideas, picked for **your** projects and emailed to you every morning.

Each morning Claude Code runs on your Mac (`claude -p`, on your own subscription). It collects candidates from Reddit, Hacker News, new GitHub repos and the Claude Code changelog, keeps only what you could act on this week, writes the brief into your copy of this repo, and pushes it. A GitHub Action emails it to you. The brief also tunes itself: it reads your recent GitHub pushes and any notes you leave in `FEEDBACK.md`, and keeps a profile of you in `READER.md`.

## Quickstart (about 10 minutes)

You need a Mac, [Claude Code](https://claude.com/claude-code) (logged in), the GitHub CLI `gh` (logged in), Node 18+ and Python 3.

1. Click **Use this template** → **Create a new repository**, and choose **Private**. Your copy will hold a profile of you.
2. Clone your copy: `gh repo clone <you>/<your-repo> && cd <your-repo>`
3. Start Claude Code: `claude`
4. Run `/setup`

Setup checks the prerequisites (and installs Playwright's Chromium and two Python packages if they're missing), asks you about five questions, writes `brief.config.json` and `READER.md`, sets the email secrets, installs a daily launchd job, and starts your first brief. That first brief takes another 10–15 minutes and arrives by email when it's done.

## Steering it

| To change | Edit |
|---|---|
| What you want more or less of | `FEEDBACK.md`: write a line under *New*; the next run folds it in |
| Your profile and projects | `READER.md` (the daily run also updates it from your GitHub activity) |
| Subreddits, Hacker News and GitHub searches | `brief.config.json` → `sources` |
| Delivery time and time zone | `brief.config.json` → `schedule`, then `python3 scripts/install_schedule.py` |
| Selection rules, sections, format | `SPEC.md` |

On Sundays the run does a deeper review: it checks which brief items you named in your own Claude Code sessions that week (`scripts/engagement.py`, which reads only what you typed and keeps no message text), leans the brief toward what you actually follow up on, and may adjust sources itself. Every change it makes is logged in `READER.md` → *Changelog*.

## Email

`.github/workflows/email.yml` sends `site/email.html` whenever a run pushes it. It reads these repository secrets (`/setup` sets them; you type the password yourself):

- Gmail: `SMTP_USER` (your address), `SMTP_PASS` (a [Gmail app password](https://myaccount.google.com/apppasswords)), optional `SMTP_HOST` and `SMTP_PORT` (default `smtp.gmail.com`, `587`)
- or Resend: `RESEND_API_KEY` and `EMAIL_FROM`
- Either way: `NOTIFY_TO`, one or more recipients, comma-separated

Re-send the latest brief with `gh workflow run email.yml`.

**Another channel (Slack, Discord, ntfy…):** add a step after "Send" in `.github/workflows/email.yml` that posts `site/email.txt` (plain text) or `site/email.json` (subject) to your webhook, with the webhook URL in a repository secret.

## When something goes wrong

- **No brief this morning?** `.github/workflows/heartbeat.yml` emails you ~2.5 hours after the run time if no brief was pushed.
- **Logs:** `.run/logs/launchd.log` and `.run/logs/<date>-brief.log`
- **Usual causes:** the Mac was off at run time (after sleep, launchd runs the missed job on wake; after a shutdown it waits for the next day), or Claude Code needs `claude` login again.
- **Rerun by hand:** `FORCE=1 scripts/run-local.sh`
- **Check the settings:** `python3 scripts/config.py --check`
- **Tests:** `bash tests/run.sh`

## Finding things later

```bash
# search past items by words and #tags
python3 scripts/items.py search worktree "#hooks"

# every token-saving tip so far
grep -rh "#tokens" briefs/ | less

# all tools with a repo, by tag
jq -r 'select(.tags|index("mcp")) | "\(.date)  \(.title)  \(.repo // .url)"' index/items.jsonl

# full text
rg -i "worktree" briefs/
```

Or ask Claude: *"Search my agent-brief repo for ideas on cutting context usage in long sessions."*

## Sources

| Source | How |
|---|---|
| Reddit (r/ClaudeCode, ClaudeAI, mcp, cursor, codex, LocalLLaMA, AI_Agents, vibecoding, PromptEngineering, BestGitHubRepos by default) | `scripts/reddit.js`: each subreddit's posts of the day come from [Arctic Shift](https://arctic-shift.photon-reddit.com), a public archive, because reddit.com blocks headless browsers. Bodies, comments and live scores for the most-discussed ones come over plain HTTP through [agent-surf](https://github.com/dwolner/agent-surf) (optional, but without it threads have no comments). Reddit's API is approval-only. |
| Hacker News | Algolia API, stories and Show HN launches matching the search terms |
| GitHub | Search API: new repos around Claude Code, MCP, skills and agents, sorted by stars |
| Claude Code releases | `CHANGELOG.md` sections newer than `state.json` |

All lists live in `brief.config.json`. Environment variables override them for one-off runs, e.g. `SUBS=ClaudeCode,mcp node scripts/reddit.js`.

## Credits

The page and email design principles are adapted from [unslop](https://github.com/heydamir/unslop) by Damir Sokolovsky (@heydamir), CC BY 4.0. Starter by [dwolner](https://github.com/dwolner).
