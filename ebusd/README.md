# ebusd configuration for the Wolf CWL-400 Excellent

ebusd decodes the bus with the CSV files in this folder; the integration reads the decoded values by
**circuit** and **message name** (`custom_components/wolf_cwl/catalog.py` is the contract,
`tests/test_ebusd_csv.py` checks both sides agree).

The CWL is a rebranded Brink Renovent Excellent. Every value is read with `40 22`, one data byte
`NN=01` with the value's ID, and a 2-byte big-endian reply. The layout is taken from the official
ENCON/Brink definitions in john30/ebusd-configuration and other Wolf users' logs; sources and open
questions are in `docs/research/wolf-cwl-ebus.md`. Every value below was read from our unit on
2026-12-06 and is plausible; the two writes were tried on 2026-12-06 and 2026-12-12.

## Contract (from `catalog.py`)

Circuit `cwl`. The values come from the CWL (slave `7c`). The panel only reads the fan stage there,
so every value is type `r1`: ebusd polls it itself.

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

Two more messages are writes (type `w`), sent only when the integration's fan stage select is used, in
this order:

| Message name | Slave | Command and ID | Value | Answer |
|---|---|---|---|---|
| `FanStageSet` | `35` (RM-2 panel) | `50 23`, `00 80 15` | stage `0`–`3`, UIN; the panel keeps it and re-sends it to the CWL | `ERR: read timeout` although taken: the panel ACKs without a response |
| `FanStageNow` | `7c` (CWL) | `40 cb`, `01 01` | stage `0`–`3`, UIR; immediate, until the panel's next message | `done` |

They are for an **RM-2** panel only; on a BM-2 the stage is set differently
(`docs/research/wolf-cwl-fan-stage-control.md`, section 4).

## Installation

Copy `cwl.csv` to ebusd's `--configpath` directory (in our setup `/etc/ebusd/csv`) and restart
ebusd. Polling needs ebusd **without** `--readonly` and **without** `--scanconfig` (no scan; ebusd
then loads every file in `--configpath`), on the adapter's enhanced port, with an own master address
that no device uses (0x30, 0x77 and 0xF1 are taken) and a slow poll (each of the 9 messages about
every 90 s):

```
EBUSD_OPTS="-d enh:<adapter>:3335 -a 0x31 --pollinterval=10 --sendretries=0 --configpath=/etc/ebusd/csv --httpport=8080"
```

`--sendretries=0` matters for writing: by default ebusd repeats a write twice when the expected
response is missing, which is always the case for `FanStageSet`.

Check with `curl http://<ebusd>:8080/data/cwl` that the names above appear and get values.

## Passive observations

ebusd in `--readonly` mode on the adapter's listen-only port:

| Master | Traffic | Role |
|---|---|---|
| 0x30 | `30 7c 40 22 01 01` → `00 01` (reads the stage); `30 7c 40 a1 06 …` (sends its stage about every minute); broadcast `30 fe 07 00 …` (date/time) | factory panel |
| 0x77 (slave 0x7C) | `40 a0` probes to other addresses; broadcast `fe 01` with error text `E100` every 10 minutes | CWL controller |
| 0xF1 | broadcast `f1 fe 08 00 …` | unknown |

The panel re-sends its own stage about every minute, so a stage written to the CWL alone is undone;
that is why `FanStageSet` goes to the panel.
