# AGENTS.md — Wolf CWL-400 Excellent Home Assistant integration

Guidance for AI coding agents (Claude Code, Codex, Copilot, Cursor, etc.). The project is in
**early development (0.x)**: the integration exists, but the eBUS messages of the ventilation unit are
still being decoded, so the message catalog is a contract waiting to be filled. The code and its
docstrings are the documentation (message contract: `catalog.py`; ebusd API facts: `ebusd_http.py`,
`ebusd_tcp.py`). Keep knowledge in code, tests, this file and `README.md`; `docs/` holds only agent
workflow files and research notes. Chat with the maintainer is in **Hungarian**; everything committed
is in **English** (Hungarian only in `translations/hu.json`).

## What it is

A native async Home Assistant integration for a **Wolf CWL-400 Excellent** heat recovery ventilation
unit on **eBUS**, through an [ebusd](https://github.com/john30/ebusd) daemon (no cloud, no MQTT):

```
CWL-400 ── eBUS ── esp-ebus adapter (WiFi) ── ebusd (Proxmox LXC) ── this integration ── HA
                                              HTTP :8080 (read)
                                              TCP  :8888 (write, opt-in)
```

It shows temperatures, fan speeds, air flows, bypass state, the filter warning and the
fan stage, and sets the fan stage if the user enabled it (RM-2 wall panel only). ebusd does
the bus work (arbitration, polling and decoding with our CSV, raw logging); the integration only reads ebusd's cache and, if the user enabled it, sends a `write` command.

The unit has a history of **rebooting when the bus was disturbed** (adapter powered from the bus,
active scanning, address clash with the factory panel). The bus is therefore treated as **fragile**:
the integration's reads cause zero bus traffic, ebusd polls only the CSV's messages slowly, and
nothing is ever written unless a user asked.

## Invariants (a change that breaks one is rejected even if tests pass)

1. **Reads cause no bus traffic.** The read path only calls ebusd's HTTP `GET /data/<circuit>` and
   never passes `required`, `poll`, `maxage` or any other parameter that makes ebusd query the bus.
   Values come from ebusd's cache: what it saw on the bus or polled itself for the CSV's `r1`
   messages. `tests/test_architecture.py` enforces it.
2. **No automatic writes.** Setup, polling, reload, diagnostics and unload send nothing over TCP.
   The TCP port is used only for a `write` command a user asked for (the fan entity).
   The integration never sends `read`, `scan`, `grab` or any other ebusd command.
3. **Write mode is off by default** (options flow). Only catalog messages with a `write_name` can be
   written, and only values from their closed `options` set. One user action sends each of its writes
   once: `write_name` (the panel, which keeps the value) and, only if that went out,
   `direct_write_name` (the CWL, for an immediate effect). Serialized, no retries, no replay; ebusd
   itself must run with `--sendretries=0`. "Sent" is not "done": the
   fan shows the chosen stage at once, but the first reading that can show the write's effect decides
   (right after the write; 75 s after sending if the direct write failed). Without one the request is
   given up after 300 s, and a failed action shows the last reading. Sensors show readings only.
4. **Never silently round or guess.** A value outside the allowed set is rejected before any I/O.
   A message ebusd does not report is absent (entity not created); a message older than the stale
   limit makes its entity unavailable, never shows an old value as current. The one exception is the
   requested value of the fan (invariant 3).
5. **The catalog is a contract with our ebusd CSV.** `catalog.py` names the circuit and the message
   names that `ebusd/` CSV files must produce. Renaming a message is a breaking change for both sides
   and is done in one change.
6. **Unique IDs are stable**: `wolf_cwl_<key>` per catalog key, plus the config entry. Renaming a key
   splits users' history.
7. **No secrets or real addresses** in the repository, logs, diagnostics or tests. Diagnostics redact
   the host; tests use `192.0.2.x` (TEST-NET-1).

## Layout

```
custom_components/wolf_cwl/
  errors.py const.py models.py catalog.py     pure core (no homeassistant imports)
  ebusd_http.py client.py                     READ path (HTTP GET only, never references writes)
  ebusd_tcp.py commands.py                    the ONLY write route (TCP `write` line)
  runtime.py                                  read client / command executor factories
  coordinator.py entity.py sensor.py binary_sensor.py fan.py
  config_flow.py diagnostics.py __init__.py   Home Assistant layer
  brand/ strings.json translations/{en,hu}.json
ebusd/        our ebusd CSV for the CWL (message names must match catalog.py)
tests/        unit + HA tests on tests/fakes.py (FakeEbusd); tests/hardware is opt-in, never in CI
docs/agents/  how the mattpocock skills use this repo (issue tracker, labels, domain docs)
```

`tests/test_architecture.py` enforces: core modules are HA-free; the read path has no write
references and no bus-querying HTTP parameters; only `ebusd_tcp.py` opens a TCP connection.

## Domain glossary

| Term | Meaning | In code |
|---|---|---|
| CWL | the Wolf ventilation unit (eBUS slave 0x7C, master 0x77) | device |
| panel | the Wolf **RM-2** wall panel on the bus (master 0x30, slave 0x35); re-sends its fan stage to the CWL every ~60 s | — |
| outdoor air (Außenluft) | fresh air entering the unit | `outdoor_air_temperature` |
| supply air (Zuluft) | air blown into the rooms (no temperature sensor) | `supply_air_flow`, `supply_fan_speed` |
| extract air (Abluft) | air taken from the rooms | `extract_air_temperature`, `extract_air_flow` |
| exhaust air (Fortluft) | air leaving the building (no temperature sensor) | `exhaust_fan_speed` |
| fan stage (Lüftungsstufe) | 0 = humidity protection, 1 = reduced, 2 = nominal, 3 = intensive | `fan_stage` |
| bypass | summer bypass flap around the heat exchanger; state initializing … calibrating | `bypass_state` |
| filter warning | the CWL reports the filter as dirty | `filter_dirty` |
| passive phase | ebusd runs `--readonly` on the adapter's listen-only port; nothing can be written | — |
| read phase | ebusd polls the CSV's `r1` messages (own address 0x31, enhanced port); no `w` messages | — |
| write phase | `w` messages after a hardware-approved write test; since 2026-12-12 for the fan stage | `write_name`, `direct_write_name` |
| requested value | a fan stage the user chose that no later reading has confirmed yet; the fan shows it until a reading decides (invariant 3) | `coordinator.requested_value` |
| circuit | ebusd's name for a message set; ours is `cwl` and includes the one write to the panel | `CIRCUIT` |

Bus masters seen so far: **0x30, 0x77, 0xF1**. ebusd must never use one of them as its own address
(`-a`); ebusd uses `0x31` from the read phase on.

## Workflow: feature requests (mattpocock main flow)

For a new feature follow the mattpocock "idea → ship" main flow. Invoke the skills with the Skill
tool; do not apply them from memory. Steps marked with `/…` can **only be started by the user**:
offer them in one line, never try to start them yourself. If the user started the flow
(e.g. `/grill-with-docs`, `/implement`), that skill leads and this section only complements it.

1. **Clarify:** for an ambiguous request or one with several decisions, `mattpocock-skills:grilling`.
   Record new or sharpened domain terms with `mattpocock-skills:domain-modeling` (see
   `docs/agents/domain.md`). Skip this step for an unambiguous request.
2. **External facts** (eBUS protocol, ebusd API, Wolf message layout, HA APIs):
   `mattpocock-skills:research`. The result goes to `docs/research/<topic>.md` with primary sources and
   open questions; the code comment points there.
3. **A question needs a runnable answer** (state model, UI variants): `mattpocock-skills:prototype`.
4. **Multi-session work:** offer `/to-spec` → `/to-tickets` → `/implement`
   (issue tracker: `docs/agents/issue-tracker.md`).
5. **Build:** protocol and decoding logic (catalog, parsing, command validation) with
   `mattpocock-skills:tdd`, red-green slice by slice. For the shape of a new module use
   `mattpocock-skills:codebase-design`. For debugging `mattpocock-skills:diagnosing-bugs`.
6. **Before committing:** `mattpocock-skills:code-review` on the diff (Standards + Spec). Fix what it
   finds, then run the quality gates and commit. **Before opening a PR:** the security review (see
   Quality gates). Write the PR description with `mattpocock-skills:pr`.
7. **Retrospective:** at the end offer `/retro`, especially if the work went sideways.

You are done when the report lists which skill was used in which step, and gives half a sentence for
each skipped step on why it was skipped.

## Working on it

- Adding a value: add a `Message` to `catalog.py` (read-only unless the maintainer asked for it
  as a control; `fan_stage` is the only one), the matching
  line in the ebusd CSV, an entity description, en + hu strings and a `FakeEbusd` entry in the tests. Unique ID is `wolf_cwl_<key>`.
- Keep `strings.json` and `translations/en.json` identical; every key needs a Hungarian translation.
- Update `README.md` and docstrings in the same change as the behaviour.

## Quality gates (all clean before proposing a change)

Set up once: `python3.13 -m venv .venv && .venv/bin/pip install -e ".[dev]" --config-settings
editable_mode=compat` (or the `uv` equivalent), then `source .venv/bin/activate`.

```
python -m pytest
ruff check . && ruff format --check .
mypy            # strict, custom_components only
```

**Security review before opening a PR**, locally: in Claude Code the `security-review` skill
(`/security-review`) on the branch's changes against `main`. Fix real findings before opening the
PR and mention the result in its description. Later pushes to an open PR need no new review.

CI also runs hassfest and HACS validation (the manifest must not list requirements that Home
Assistant itself provides, e.g. `aiohttp`). Tests use `FakeEbusd`; real sleeps stay below 0.5 s.

## Hardware

- The live setup (ebusd host, adapter address, Proxmox container) is the maintainer's; addresses are
  never committed. Ask in chat when you need them.
- Reading ebusd's HTTP `/data` is harmless (cache only) and may be used for analysis. Anything that
  reaches the bus — `ebusctl read`, `scan`, `write`, changing ebusd options, restarting the adapter —
  needs the maintainer's explicit approval in chat, every time.
- Any hardware write needs separate human approval and a recovery plan (one message, observe the
  unit for a reboot, restore). `tests/hardware/` (opt-in, `WOLF_CWL_HW_HOST`, writes also need
  `WOLF_CWL_HW_WRITE_OK=1`) is the place for such tests, never CI.
- A writable catalog message is offered only with write mode on. Before the maintainer turns write
  mode on for real, the write needs a hardware-approved test (pattern above).
- Validated so far: ebusd receives the bus (four masters with ebusd at 0x31) and, in the read phase
  (2026-12-06), every polled CSV message reads back plausibly. Our unit has no humidity sensor. The
  fan stage write (`FanStageSet`, then `FanStageNow`) is verified since 2026-12-12 between stages 2
  and 3 with the panel in manual mode; stages 0 and 1 and the panel's Auto mode are not.

## Git, versioning and releases

Semantic versioning. **Every merge to `main` raises the version**; the agent picks the level:

- **Major:** breaking (removed/renamed options, entities, catalog messages, changed `unique_id`).
  While on `0.x`, breaking raises **minor**; `1.0.0` is the maintainer's decision.
- **Minor:** backward-compatible feature or behaviour change.
- **Patch:** bug fix, or no user-visible behaviour change (docs, tests, CI, refactoring, branding).

In the same PR as the change: raise `version` in `manifest.json` and `pyproject.toml` and in the
README status line `(X.Y.Z,`; add a CHANGELOG section on top (`## X.Y.Z (unreleased, beta)`); state
the level and reason in the PR description. `tests/test_version.py` enforces agreement.

`main` is protected by a repository ruleset with no bypass, the maintainer included: no direct
pushes, force pushes or deletion; every change lands through a pull request that only the
maintainer merges. **Squash merge is the only allowed method**, so one PR becomes one commit on
`main` whose title is the PR title and whose message is the PR description: write both as the final
commit message (English, with the attribution lines). Merging requires these checks to pass:
`pytest`, `ruff + mypy`, `hassfest`, `HACS validation`. Renaming a workflow job means updating the
ruleset's required checks in the same change, or every PR waits for a check that never runs.

GitHub Actions are pinned to commit SHAs (Dependabot keeps them current). There is no security
review in CI (it would need an API key secret): run it locally before opening a PR (see Quality
gates).

Releases (HACS installs from GitHub releases): after the merge, with CI, Hassfest and HACS
validation green on `main`, create a GitHub release `v<version>` (tag on the squash commit, not a
pre-release) whose body is the CHANGELOG section. Only on the maintainer's request.
