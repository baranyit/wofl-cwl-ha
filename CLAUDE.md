@AGENTS.md

## Claude Code specifics

- Talk to the maintainer in Hungarian; keep reports short: what changed, what was verified, what is
  left. Everything committed stays in English.
- Use the mattpocock skills (plugin `mattpocock-skills`, enabled in `.claude/settings.json`) as the
  workflow section of `AGENTS.md` describes. If the plugin is missing, say so instead of improvising.
- Never run commands that reach the eBUS (see **Hardware**) without the maintainer's approval in this
  chat. Reading ebusd's HTTP `/data` is fine.
- Commits and PR descriptions end with the attribution lines the session gives you.
