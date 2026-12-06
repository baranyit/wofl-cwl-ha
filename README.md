<p align="center">
  <img src="custom_components/wolf_cwl/brand/icon@2x.png" alt="Wolf CWL for Home Assistant" width="160">
</p>

# Wolf CWL-400 Excellent for Home Assistant

[![CI](https://github.com/baranyit/wofl-cwl-ha/actions/workflows/ci.yml/badge.svg)](https://github.com/baranyit/wofl-cwl-ha/actions/workflows/ci.yml)
[![Hassfest](https://github.com/baranyit/wofl-cwl-ha/actions/workflows/hassfest.yml/badge.svg)](https://github.com/baranyit/wofl-cwl-ha/actions/workflows/hassfest.yml)
[![HACS validation](https://github.com/baranyit/wofl-cwl-ha/actions/workflows/hacs.yml/badge.svg)](https://github.com/baranyit/wofl-cwl-ha/actions/workflows/hacs.yml)

Status: early beta (0.3.0, 2026-12-06). The ebusd CSV follows the Brink/ENCON message layout the CWL
shares, and every polled value reads back plausibly on our unit; nothing is writable yet.

A custom integration for a Wolf CWL-400 Excellent heat recovery ventilation unit on eBUS. It talks to
an [ebusd](https://github.com/john30/ebusd) daemon that polls the unit through an eBUS adapter.
Local only: no cloud, no MQTT broker.

```
CWL-400 ── eBUS ── eBUS adapter ── ebusd ──HTTP (read) / TCP (write, opt-in)── Home Assistant
```

## What you get

| Kind | Entities |
|---|---|
| Temperatures | outdoor air, extract air (the CWL has no supply- or exhaust-air sensor) |
| Other metrics | supply and exhaust fan speed, supply and extract air flow (no humidity: our unit has no humidity sensor) |
| States | bypass (initializing, opening, closing, open, closed, error, calibrating), fan stage (0 humidity protection, 1 reduced, 2 nominal, 3 intensive) |
| Binary sensor | filter (on = dirty) |
| Control | none yet: the **fan stage** select appears only once a stage write is verified on hardware |

An entity is created only for values ebusd's configuration defines. A value not updated for 15
minutes shows as unavailable instead of an old number (ebusd polls each one about every 90 s). When
ebusd loses the bus signal, every entity becomes unavailable.

## How it stays gentle with the bus

- The integration's polling reads ebusd's cache (`GET /data/cwl`) and causes **no bus traffic**.
- ebusd polls only the 9 messages of our CSV, one every 10 s (`--pollinterval=10`), with its own
  master address, and never scans.
- Nothing is ever written: the CSV has no write messages and the catalog no writable value. Once the
  fan stage write is verified, it will still need write mode in the options and a user action, one
  `write` command per change, no retries.

## Setup

1. Run ebusd with its HTTP port enabled (`--httpport=8080`) and the CSV from [`ebusd/`](ebusd/) in its
   `--configpath`, without `--scanconfig` and without `--readonly` (it has to poll): see
   [`ebusd/README.md`](ebusd/README.md).
2. Install via HACS (custom repository `baranyit/wofl-cwl-ha`, type *Integration*) or copy
   `custom_components/wolf_cwl` into your config folder, then restart Home Assistant.
3. *Add integration → Wolf CWL*: ebusd host, HTTP port (8080) and command port (8888).
4. Options: poll interval and **fan stage control** (off by default).

## Hardware validation

| What | Result |
|---|---|
| ebusd on the bus | verified: passively (three masters), then polling as 0x31 (four masters) |
| Fan stage read by the panel (`40 22` ID `01`) | seen passively |
| Polled values (temperatures, fan speeds, flows, bypass, filter) | read from the unit, plausible (2026-12-06, read phase) |
| Writing the fan stage | **not yet**: the panel re-sends its stage every minute; needs a hardware-approved test |

## Development

See [AGENTS.md](AGENTS.md). Quality gates: `python -m pytest`, `ruff check . && ruff format --check .`, `mypy`.
