---
updated:
updated_by: /setup
---

# Reader profile

The brief exists for one reader. This file is how each run knows them. `/setup` writes the first version from a short interview; the daily run keeps it current from evidence (see *How this file changes*). You can edit any of it, and your edits win.

Scope: your work, tools, projects and taste. Never finances, family, health, home or anything an employer would consider confidential (ticket numbers, internal hostnames, colleague names, customer or client details).

## Who
<!-- filled by /setup: name, what you do, how you use coding agents -->

## Work
<!-- filled by /setup: the stack and recurring work the brief should help with -->

## How they work with agents
<!-- filled by /setup, then refined from feedback: e.g. plan-first, parallel sessions, review habits, what they automate -->

## Projects

Status: **active** = touched in the last ~3 weeks, **warm** = within ~2 months, **dormant** = older. *Watch for* = what kinds of items would help.

| Project | Status | What it is | Watch for |
|---|---|---|---|
<!-- filled by /setup; the daily run adds projects from your GitHub pushes -->

## Taste
- Open-source and self-hosted first; commercial options last, and labeled as commercial.
<!-- add design, tooling or writing preferences here -->

## What they want from the brief
- More: things to try today, token and context savers, OSS with a repo, multi-agent and review patterns, hooks and guardrails, verification and eval techniques, measured comparisons, unusual builds.
- Less: model hype and rumors (one line at most), drama, memes, beginner questions, vendor promos dressed as posts.
- Writing: lead with the point, give exact commands and flags, state how a thing works, label single runs and unverified claims.

## Recent signals
<!-- Newest first. One line each: date · source · what it suggests. Keep ~30 lines; fold older ones into the table above. -->

## How this file changes
Each daily run:
1. Gathers evidence: repos the reader pushed to in the last 7 days (recent commit subjects and README one-liners) and new notes in `FEEDBACK.md`.
2. Updates *Projects* (status, what it is, watch-for) and *Recent signals* only where the evidence says something new. Adds a project when a repo shows sustained activity (commits on more than one day). Changes taste or preferences only from the reader's own feedback.
3. Folds feedback in directly. Feedback beats inference.
4. Records each change in *Changelog*, with the evidence.

On Sundays the run does a deeper review: re-marks stale projects warm or dormant, folds old signals into the table, and may adjust the sources in `brief.config.json` or the selection bar and sections in `SPEC.md` when the profile has drifted from what the brief collects. Every such change is logged here and called out in that day's brief.

## Changelog
