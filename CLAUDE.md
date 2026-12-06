@AGENTS.md

## Claude Code specifics

- Talk to the maintainer in Hungarian; keep reports short: what changed, what was verified, what is
  left. Everything committed stays in English.
- Use the mattpocock skills (plugin `mattpocock-skills`, enabled in `.claude/settings.json`) as the
  workflow section of `AGENTS.md` describes. If the plugin is missing, say so instead of improvising.
- Never run commands that reach the eBUS (see **Hardware**) without the maintainer's approval in this
  chat. Reading ebusd's HTTP `/data` is fine.
- Commits and PR descriptions end with the attribution lines the session gives you.

## Agent skills

Every change follows the mattpocock main flow in `AGENTS.md` (Workflow: feature requests), with the
security review before opening a PR.

### Issue tracker

GitHub Issues of `baranyit/wofl-cwl-ha`, through the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`,
`wontfix`), all present in the repo. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root, created lazily; until then the
glossary table in `AGENTS.md`. See `docs/agents/domain.md`.
