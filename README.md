<p align="center">
  <img src="custom_components/wolf_cwl/brand/icon@2x.png" alt="Wolf CWL for Home Assistant" width="160">
</p>

# Wolf CWL-400 Excellent for Home Assistant

[![CI](https://github.com/baranyit/wofl-cwl-ha/actions/workflows/ci.yml/badge.svg)](https://github.com/baranyit/wofl-cwl-ha/actions/workflows/ci.yml)
[![Hassfest](https://github.com/baranyit/wofl-cwl-ha/actions/workflows/hassfest.yml/badge.svg)](https://github.com/baranyit/wofl-cwl-ha/actions/workflows/hassfest.yml)
[![HACS validation](https://github.com/baranyit/wofl-cwl-ha/actions/workflows/hacs.yml/badge.svg)](https://github.com/baranyit/wofl-cwl-ha/actions/workflows/hacs.yml)

Status: early beta (0.1.0, 2026-12-06). The integration works end to end, but the unit's eBUS messages
are not decoded yet, so until the ebusd CSV is filled in it shows no values.

A custom integration for a Wolf CWL-400 Excellent heat recovery ventilation unit on eBUS. It talks to
an [ebusd](https://github.com/john30/ebusd) daemon that listens to the bus through an eBUS adapter.
Local only: no cloud, no MQTT broker.

```
CWL-400 ── eBUS ── eBUS adapter ── ebusd ──HTTP (read) / TCP (write, opt-in)── Home Assistant
```

## What you get

| Kind | Entities |
|---|---|
| Temperatures | outdoor, supply, extract and exhaust air |
| Other metrics | extract air humidity, supply and exhaust fan speed, air flow, fan stage |
| Binary sensor | bypass open |
| Control (off by default) | **Fan stage** select (0 humidity protection, 1 reduced, 2 nominal, 3 intensive) |

An entity is created only for values ebusd's configuration defines. A measurement not seen on the bus
for 15 minutes shows as unavailable instead of an old number; the fan stage and bypass state, which
may be sent only when they change, keep their last value. When ebusd loses the bus signal, every
entity becomes unavailable.

## How it stays gentle with the bus

- Polling reads ebusd's cache (`GET /data/cwl`) and causes **no bus traffic**.
- Nothing is ever written unless you enabled writing in the options **and** changed the fan stage.
  Each change is one `write` command; there are no retries.
- ebusd itself can run `--readonly` on the adapter's listen-only port; writing then fails visibly.

## Setup

1. Run ebusd with its HTTP port enabled (`--httpport=8080`) and the CSV from [`ebusd/`](ebusd/) in its
   `--configpath`. For reading only, `-d <adapter>:3334 --readonly` is enough.
2. Install via HACS (custom repository `baranyit/wofl-cwl-ha`, type *Integration*) or copy
   `custom_components/wolf_cwl` into your config folder, then restart Home Assistant.
3. *Add integration → Wolf CWL*: ebusd host, HTTP port (8080) and command port (8888).
4. Options: poll interval and **fan stage control** (off by default).

## Hardware validation

| What | Result |
|---|---|
| ebusd receives the CWL's bus passively | verified (three bus masters seen) |
| Decoding temperatures, humidity, fan speeds, bypass | **not yet**: the CSV in `ebusd/` is a draft |
| Writing the fan stage | **not yet**: needs a decoded write message and a hardware-approved test |

## Development

See [AGENTS.md](AGENTS.md). Quality gates: `python -m pytest`, `ruff check . && ruff format --check .`, `mypy`.
