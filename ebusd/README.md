# ebusd configuration for the Wolf CWL-400 Excellent

ebusd decodes the bus with the CSV files in this folder; the integration reads the decoded values by
**circuit** and **message name** (`custom_components/wolf_cwl/catalog.py` is the contract,
`tests/test_ebusd_csv.py` checks both sides agree).

The CWL is a rebranded Brink Renovent Excellent. Every value is read with `40 22`, one data byte
`NN=01` with the value's ID, and a 2-byte big-endian reply. The layout is taken from the official
ENCON/Brink definitions in john30/ebusd-configuration and other Wolf users' logs; sources and open
questions are in `docs/research/wolf-cwl-ebus.md`. Every message below was read from our unit on
2026-12-06 with plausible values.

## Contract (from `catalog.py`)

Circuit `cwl`, slave `7c`. The factory panel only reads the fan stage, so every message is type
`r1`: ebusd polls it itself. Nothing is written (no `w` lines) until a fan stage write passes a
hardware-approved test.

| Message name | ID | Value | Type |
|---|---|---|---|
| `FanStage` | `01` | fan stage `0`–`3` (humidity protection, reduced, nominal, intensive) | UIR |
| `ExtractAirTemp` | `07` | extract air (from the rooms) temperature, °C | SIR /10 |
| `OutdoorAirTemp` | `08` | outdoor air temperature, °C | SIR /10 |
| `SupplyFanSpeed` | `02` | supply fan speed, rpm | UIR |
| `ExhaustFanSpeed` | `03` | exhaust fan speed, rpm | UIR |
| `SupplyAirFlow` | `0b` | actual supply air flow, m³/h | UIR |
| `ExtractAirFlow` | `0c` | actual extract air flow, m³/h | UIR |
| `BypassState` | `0e` | `initializing`, `opening`, `closing`, `open`, `closed`, `error`, `calibrating` | UIR list |
| `FilterDirty` | `18` | `no` / `yes` | UIR list |

The CWL has no supply- or exhaust-air temperature sensor, and ours has no humidity sensor (ID `21`,
humidity boost state, reads 2 = sensor not active; ID `20` reads 0.0). Type ID `04` reads 28, which
is not in Brink's type table.

## Installation

Copy `cwl.csv` to ebusd's `--configpath` directory (in our setup `/etc/ebusd/csv`) and restart
ebusd. Polling needs ebusd **without** `--readonly` and **without** `--scanconfig` (no scan; ebusd
then loads every file in `--configpath`), on the adapter's enhanced port, with an own master address
that no device uses (0x30, 0x77 and 0xF1 are taken) and a slow poll (each of the 9 messages about
every 90 s):

```
EBUSD_OPTS="-d enh:<adapter>:3335 -a 0x31 --pollinterval=10 --configpath=/etc/ebusd/csv --httpport=8080"
```

Check with `curl http://<ebusd>:8080/data/cwl` that the names above appear and get values.

## Passive observations

ebusd in `--readonly` mode on the adapter's listen-only port:

| Master | Traffic | Role |
|---|---|---|
| 0x30 | `30 7c 40 22 01 01` → `00 01` (reads the stage); `30 7c 40 a1 06 …` (sends its stage about every minute); broadcast `30 fe 07 00 …` (date/time) | factory panel |
| 0x77 (slave 0x7C) | `40 a0` probes to other addresses; broadcast `fe 01` with error text `E100` every 10 minutes | CWL controller |
| 0xF1 | broadcast `f1 fe 08 00 …` | unknown |

The panel re-sends its own stage about every minute, so a stage written with `40 a1` would be
overridden; that is why writing waits for a hardware test (see the research notes for `40 cb`).
