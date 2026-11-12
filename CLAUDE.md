# Agent Brief

A daily AI-coding news brief for one reader, run by `claude -p` from `scripts/run-local.sh` on a schedule.

- Interactive session and `python3 scripts/config.py --check` fails: this copy isn't set up yet. Suggest running `/setup`.
- Unattended runs (`claude -p` with `prompts/daily-brief.md`) follow that prompt and `SPEC.md`, and ignore the line above.
- Settings and sources: `brief.config.json`. Reader profile: `READER.md`. What gets picked and how it's written: `SPEC.md`.
- Never print, ask for in chat, or commit secrets (Gmail app password, Resend key). The user types them into `gh secret set` themselves.
- Tests: `bash tests/run.sh`.
