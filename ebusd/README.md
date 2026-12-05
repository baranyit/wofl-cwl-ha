# ebusd configuration for the Wolf CWL-400 Excellent

ebusd decodes the bus with the CSV files in this folder; the integration reads the decoded values by
**circuit** and **message name** (`custom_components/wolf_cwl/catalog.py` is the contract). There is
no official ebusd configuration for the Wolf CWL, so this CSV is built from passive logs.

## Contract (from `catalog.py`)

Circuit: `cwl`. Every name below must exist as a message ebusd lists in `GET /data/cwl` without the
`write` query parameter (types `r` or `u`, usually passive). The first field is read unless the
catalog names a field.

| Message name | Value | Unit |
|---|---|---|
| `OutdoorAirTemp` | outdoor air temperature | °C |
| `SupplyAirTemp` | supply air temperature | °C |
| `ExtractAirTemp` | extract air temperature | °C |
| `ExhaustAirTemp` | exhaust air temperature | °C |
| `ExtractAirHumidity` | extract air relative humidity | % |
| `SupplyFanSpeed` | supply fan speed | rpm |
| `ExhaustFanSpeed` | exhaust fan speed | rpm |
| `AirFlow` | air flow | m³/h |
| `BypassState` | bypass flap open (on/off, 1/0, open/closed) | — |
| `FanStage` | fan stage `0`–`3`; also needs a `w` message of the same name to be writable | — |

## Installation

Copy the CSV files to ebusd's `--configpath` directory (in our setup `/etc/ebusd/csv`) and restart
ebusd. Without `--scanconfig` ebusd loads all files from that path. Check with
`curl http://<ebusd>:8080/data/cwl` that the names above appear.

## Passive observations so far

ebusd in `--readonly` mode on the adapter's listen-only port, first minutes after start:

| Master | Traffic | Likely role |
|---|---|---|
| 0x30 | `30 7c 40 22 01 01` → `00 01`; `30 7c 40 a1 06 …` → `24 00`; broadcast `30 fe 07 00 …` (date/time) | factory panel |
| 0x77 (slave 0x7C) | a `40 a0` frame about every 5 s, its second byte counting up; answers 0x30 | CWL controller |
| 0xF1 | broadcast `f1 fe 08 00 …` | unknown |

Open: which `40 xx` frames carry which temperature, the humidity, fan speeds and bypass state, and
whether the panel overwrites a fan stage written by ebusd.
