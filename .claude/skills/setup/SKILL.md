---
name: setup
description: Set up this Agent Brief copy for its reader — check prerequisites, interview them, write brief.config.json and READER.md, set email secrets, install the daily schedule, and start the first brief. Use when the user runs /setup or when `python3 scripts/config.py --check` fails in an interactive session.
---

# Set up the Agent Brief

Goal: from a fresh private copy of this template to a scheduled daily brief in about 10 minutes of the user's attention. Work through the steps in order. Every step is safe to rerun, so if `/setup` is run again, check what's already done (config filled, secrets present, plist installed) and skip to the first unfinished step.

Ask **one question per message**. Offer the default in brackets so the user can just say "yes". Keep your own messages short.

**If any step fails:** stop, and tell the user exactly which steps are done, which remain, and what went wrong. Say they can fix it and run `/setup` again.

## 1. Prerequisites

Run `bash scripts/check_prereqs.sh`. For each `missing` line, show the fix and ask before running it. You may install `playwright`, `chromium` and the Python packages yourself after a yes. The user must install and log in to `claude` and `gh` themselves: `gh auth login` is interactive, so ask them to run it in a separate Terminal window and tell you when it's done. Rerun the check until the exit code is 0.

An `optional agent-surf` line is not a blocker. Offer it once [default: yes]: it fetches Reddit threads without a browser. reddit.com now blocks headless browsers, so without it the brief gets Reddit posts from the archive but no comments. Its fix line installs Deno with Homebrew, clones it and runs its `install.sh`, which also adds a `web-scraping` skill to `~/.claude/skills`. Say that before running it. If they say no, the brief tries the browser for threads, which reddit.com will likely block.

## 2. The repo must be private

Run `gh repo view --json nameWithOwner,visibility`.
- If `visibility` is `PUBLIC`: stop. Explain that this repo will hold a profile of them, and offer `gh repo edit --visibility private --accept-visibility-change-consequences`. Continue only once it is private.
- Keep `nameWithOwner` for `repo` in the config.
- Also confirm the remote is theirs (not the starter template): `nameWithOwner` must not be the template's own repo. If it is, tell them to click "Use this template" and clone their copy.

## 3. Interview

Gather these, one at a time:
1. **Name**, and what they do (role, stack, the work they want the brief to help with).
2. **What they're building now**: 1–5 projects, each with a line on what it is. For each, ask what kind of news would help ("watch for").
3. **GitHub username** [default: `gh api user --jq .login`]. The daily run reads their recent pushes from it.
4. **Time zone** [default: from `readlink /etc/localtime`, the part after `zoneinfo/`] and **delivery time** [06:00]. The run starts at that time and the email lands 10–20 minutes later.
5. **Email**: where to send it [default: `gh api user --jq .email`, if set], and how to send it: a Gmail account with an app password (simplest), or Resend. Ask anything they want more or less of, or skip it.

Git identity for the brief's commits: `git config user.name` / `git config user.email` [confirm, or use the GitHub noreply address `<id>+<login>@users.noreply.github.com`].

## 4. Write the files and commit (don't push yet)

- `brief.config.json`: set `reader.name`, `reader.github_user`, `reader.git_name`, `reader.git_email`, `repo`, `schedule.timezone` and `schedule.time`. Leave `sources` and `model` as they are unless the user asked for changes. Then run `python3 scripts/config.py --check`; it must print `ok`.
- `READER.md`: fill *Who*, *Work*, *How they work with agents* (only what they told you), the *Projects* table (status `active` for what they're building now) and any taste or preferences they gave. Set `updated:` to today. Add a first *Changelog* line: `<date> · seeded from the /setup interview`. Remove the `<!-- filled by /setup -->` comments you replaced.
- Commit both: `git add brief.config.json READER.md && git commit -m "setup: reader profile and config"`.

Never write anything about their finances, family, health or home, or employer-confidential details, even if they mention them.

## 5. Email secrets (before the first push)

Set the non-secret values yourself:
- Gmail: `gh secret set SMTP_USER -b "<address>"`, `gh secret set NOTIFY_TO -b "<recipients>"`. `SMTP_HOST` and `SMTP_PORT` default to Gmail and only need setting for another provider.
- Resend: `gh secret set EMAIL_FROM -b "<from>"`, `gh secret set NOTIFY_TO -b "<recipients>"`.

The password or API key is never typed into this chat, and `gh` needs a real terminal to prompt for it. Ask the user to open a separate Terminal window and run, with their repo filled in:
- Gmail: create an app password at https://myaccount.google.com/apppasswords (needs 2-step verification), then `gh secret set SMTP_PASS --repo <owner/name>` and paste it at the prompt.
- Resend: `gh secret set RESEND_API_KEY --repo <owner/name>` and paste the key at the prompt.

If they paste a secret into chat anyway, don't repeat it. Tell them to revoke it and create a new one, and keep going once they've set the new one through `gh secret set`.

Confirm with `gh secret list`: the names must be present. Then `git push origin HEAD:main`.

**Prove the email works** before going on (a secret can be stored empty): run `gh workflow run heartbeat.yml -f date=2000-01-01`, which sends an "Agent Brief missing for Sat Jan 1" test alert. Ask the user to confirm it arrived. If it didn't, `gh run list --workflow heartbeat.yml --limit 1` and `gh run view <id> --log` show why; fix the secret and retry.

## 6. Schedule

Run `python3 scripts/install_schedule.py`. It writes `~/Library/LaunchAgents/com.<github_user>.agent-brief.plist`, loads it, and updates the heartbeat workflow's cron and time zone. If it refuses because a plist exists that it didn't create, stop and show the user the path; don't remove it.

Then commit and push the heartbeat change: `git add .github/workflows/heartbeat.yml && git commit -m "setup: heartbeat schedule" && git push origin HEAD:main`.

Check with `launchctl print gui/$(id -u)/com.<github_user>.agent-brief | head -5`.

## 7. First brief

Start it through launchd, so the first run also proves the scheduled job works: `launchctl kickstart gui/$(id -u)/com.<github_user>.agent-brief`. It takes about 10–15 minutes (Reddit alone takes ~4) and keeps going if this session ends. The email arrives when the run pushes. Progress: `.run/logs/launchd.log` and `.run/logs/<date>-brief.log`.

## 8. Done

Tell the user, briefly:
- what was set up: config, profile, secrets, daily job at <time> <tz>, and a heartbeat email if a brief is missing ~2.5 hours later
- that the first brief is running, and where to see the logs
- how to steer it: notes in `FEEDBACK.md`, sources in `brief.config.json`, rules in `SPEC.md`
- how to rerun: `FORCE=1 scripts/run-local.sh`; re-send: `gh workflow run email.yml`
- that the Mac must be awake (or asleep, not shut down) at run time
