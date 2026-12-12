<p align="center">
  <img src="custom_components/wolf_cwl/brand/icon@2x.png" alt="Wolf CWL for Home Assistant" width="160">
</p>

# Wolf CWL-400 Excellent for Home Assistant

[![CI](https://github.com/baranyit/wofl-cwl-ha/actions/workflows/ci.yml/badge.svg)](https://github.com/baranyit/wofl-cwl-ha/actions/workflows/ci.yml)
[![Hassfest](https://github.com/baranyit/wofl-cwl-ha/actions/workflows/hassfest.yml/badge.svg)](https://github.com/baranyit/wofl-cwl-ha/actions/workflows/hassfest.yml)
[![HACS validation](https://github.com/baranyit/wofl-cwl-ha/actions/workflows/hacs.yml/badge.svg)](https://github.com/baranyit/wofl-cwl-ha/actions/workflows/hacs.yml)

Status: early beta (0.5.0, 2026-12-12). The ebusd CSV follows the Brink/ENCON message layout the CWL
shares, and every polled value reads back plausibly on our unit. The fan stage can be set on a system
with a Wolf **RM-2** wall panel (opt-in).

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
| Control | **Ventilation** fan: off and three speeds (only with write mode on, off by default) |

An entity is created only for values ebusd's configuration defines. A value not updated for 15
minutes shows as unavailable instead of an old number (ebusd polls each one about every 90 s). When
ebusd loses the bus signal, every entity becomes unavailable.

### Setting the fan stage

| Fan | Stage |
|---|---|
| off | 0 humidity protection (the unit keeps running) |
| 33 % | 1 reduced |
| 66 % | 2 nominal |
| 100 % | 3 intensive |

Turning the fan on without a speed sets stage 1; if it is already on, it keeps its stage. A percentage
in between is refused, not rounded (34, 67 and 99 are accepted, because some
clients round the steps that way).

The RM-2 panel re-sends its own stage to the CWL about every minute, so a stage written to the CWL
alone is soon undone. One change of the fan therefore sends two writes: the stage to the panel, then,
if that went out, the same stage to the CWL, which switches at once.

- The fan shows the chosen stage at once. The first reading of the CWL taken after the write decides:
  if it has another stage, the fan goes back to that one. If the second write (to the CWL) failed, the
  fan waits 75 s for the panel to pass the stage on. Without any new reading it goes back after 5 minutes.
  If ebusd's answer is lost, the action fails and the fan shows the last reading.
  The **Fan stage** sensor always shows the stage as read, so it follows a minute or two later.
- If the unit did not keep the stage, a warning is logged and diagnostics list it.
- If the write to the panel does not go out, the action fails with an error and nothing else is sent.
  Nothing is ever repeated automatically: choose the stage again. If only the second write fails, it
  is listed in diagnostics and the unit switches with the panel's next message instead. (About 3 % of the transmissions break
  off on our WiFi adapter.)
- With the panel in manual mode the stage stays. In automatic mode the RM-2 manual says a stage
  changed by hand lasts until the next switching time; we have not tested that over eBUS.
- Other panels (BM-2, BML) use other messages: do not turn write mode on with them.

## How it stays gentle with the bus

- The integration's polling reads ebusd's cache (`GET /data/cwl`) and causes **no bus traffic**.
- ebusd polls only the 9 messages of our CSV, one every 10 s (`--pollinterval=10`), with its own
  master address, and never scans.
- Nothing is written unless write mode is on **and** a user (or an automation of yours) changes the
  fan stage: then one write to the panel and one to the CWL, no retries. ebusd has to run with
  `--sendretries=0`, or it repeats the write to the panel by itself.

## Setup

1. Run ebusd with its HTTP port enabled (`--httpport=8080`) and the CSV from [`ebusd/`](ebusd/) in its
   `--configpath`, without `--scanconfig` and without `--readonly` (it has to poll): see
   [`ebusd/README.md`](ebusd/README.md).
2. Install via HACS (custom repository `baranyit/wofl-cwl-ha`, type *Integration*) or copy
   `custom_components/wolf_cwl` into your config folder, then restart Home Assistant.
3. *Add integration → Wolf CWL*: ebusd host, HTTP port (8080) and command port (8888).
4. Options: poll interval and **fan stage control** (off by default; needs an RM-2 panel, the write
   messages of `ebusd/cwl.csv` and ebusd's `--sendretries=0`).

## Hardware validation

| What | Result |
|---|---|
| ebusd on the bus | verified: passively (three masters), then polling as 0x31 (four masters) |
| Fan stage read by the panel (`40 22` ID `01`) | seen passively |
| Polled values (temperatures, fan speeds, flows, bypass, filter) | read from the unit, plausible (2026-12-06, read phase) |
| Fan stage written to the RM-2 panel (`50 23` ID `80 15`) | verified (2026-12-12): 3 → 2, the CWL followed with the panel's next message and kept it |
| Fan stage written to the CWL (`40 CB`) | verified (2026-12-06): switches at once, until the panel's next message |
| Both in one action, as the fan does | verified (2026-12-12): 2 → 3 and 3 → 2, each held for the 5 minutes watched; the panel in manual mode |

## Development

See [AGENTS.md](AGENTS.md). Quality gates: `python -m pytest`, `ruff check . && ruff format --check .`, `mypy`.
