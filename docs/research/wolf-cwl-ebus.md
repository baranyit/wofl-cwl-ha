# Wolf CWL Excellent on eBUS: protocol notes for ebusd

Researched 2026-12-06 from public sources only (no traffic was sent to the bus). Ratings: **[F]** = a public source shows raw frames. **[C]** = a public config file says so, but no frames shown. **[I]** = my own inference.

## Short answer

- The Wolf CWL-300/400 Excellent is a rebranded **Brink Renovent Excellent**. It identifies as manufacturer **0x40 = ENCON**. All of its own messages use **PB 0x40**. The ebusd-configuration repo has a ready Brink/Wolf file for slave **0x7C** (`src/encon/7c..excellent.tsp`). [C]
- Defaults: the Excellent 300 is master **0x37** / slave **0x3C**. The Excellent 400 is master **0x77** / slave **0x7C**. So a unit at 0x77/0x7C is most likely a **CWL-400**. [F for 0x37/0x3C and 0x77/0x7C; I for "400"]
- Read a value with **`40 22`**: request NN=01, data = one ID byte. The reply is 2 bytes, big-endian (ebusd `UIR`/`SIR`). [F]
- Read settings with **`40 50`**: request NN=01 plus the ID. The reply is 10 bytes: current, min, max, step, default, each a big-endian 2-byte value. [F]
- Write settings with **`40 80`**. [C]
- Set the fan stage with **`40 A1`**: the stage as a 4-byte value `00 0s 00 0s` (big-endian ULR). The setting is temporary, and the wall panel re-sends its own stage about once a minute. [F]
- The panel only polls the fan stage. Temperatures, humidity, rpm, flow and bypass are **not on the bus unless someone asks**. ebusd has to poll them itself, so it cannot run with `--readonly`. [F for our capture]
- The unit has only **2 built-in temperature sensors**: outdoor air (`08`) and extract air from the house (`07`, "Ablufttemperatur"). A 3rd sensor (`1a`) is optional. **Supply-air and exhaust-air temperatures are not measured.** [C, plus the manual's error list]

## Command table

Request bytes are given as `PBSB NN DD`. The reply data is shown without its NN byte.

| Command | Meaning | Data layout | Source | Confidence |
|---|---|---|---|---|
| `4022 01 01` | Fan stage | UIR. Wolf: 0=Feuchteschutz, 1=Reduziert, 2=Normal, 3=Intensiv. Brink: 0=Holiday, 1=Reduced, 2=Normal, 3=High, 4=Auto | [S1][S2][S8] | F |
| `4022 01 07` | Extract-air temp from the house (Brink "InsideTemperature") | SIR /10 °C. Frame `003c40220107 / 0200e4` = 22.8 °C | [S2] | F |
| `4022 01 08` | Outdoor-air temp | SIR /10 °C. Frame `…0108 / 020045` = 6.9 °C | [S2] | F |
| `4022 01 1a` | Optional extra temp sensor | SIR /10 °C | [S1][S4] | C |
| `4022 01 20` | Relative humidity (needs the RH sensor, "Plus" model; **our unit has none**: reads 0.0, ID `21` = 2) | SIR /10 % in Brink files, UIR /10 in lukics' file | [S1][S2] | C |
| `4022 01 21` | Humidity boost state | UIR enum | [S1] | C |
| `4022 01 02` / `03` | Actual supply / extract fan speed | UIR rpm. 696 / 708 rpm in a decoded ebusd log | [S1][S2] | F (decoded, not hex) |
| `4022 01 09` / `0a` | Supply / extract flow setpoint | UIR m³/h | [S1][S9] | F (decoded) |
| `4022 01 0b` / `0c` | Actual supply / extract flow | UIR m³/h | [S1][S9] | F (decoded) |
| `4022 01 0e` | Bypass status | UIR: 0=Init, 1=Opening, 2=Closing, 3=Open, 4=Closed, 5=Error, 6=Calibrating | [S1][S2] | F (decoded "Closed") |
| `4022 01 0d` / `0f` / `10` / `16` / `18` | Bypass current / preheater status / preheater % / frost status / filter dirty | UIR (enums are in the file) | [S1] | C |
| `4022 01 14` / `15` | Supply / extract pressure | UIR /10 Pa. Frame `…0114 / 020208` = 52.0 Pa | [S2] | F |
| `4022 01 00` | Software version | STR:13. Frame `…0100 / 0d53312e30352e3037…` = "S1.05.07 0004" | [S2] | F |
| `4050 01 xx` | Read a setting: 01-03 = flow for stages 1-3, 21 = stage 0, 04 = bypass temp, 1b = bypass mode, 24 = operating hours (×5), 22 = filter days | 5× UIR. Frame `003c4050011c / 0a0144000007d000010144` | [S1][S3] | F |
| `4080 xx` | Write a setting (same IDs as 4050) | UIR / SIR | [S1][S2] | C (no write success reported) |
| `40A1` | Set fan stage (temporary). Brink tool calls it "ApplianceStatus", HEX:6 | ULR `00 0s 00 0s` (the panel adds `00 00`). The 1-byte reply is decoded by lukics as bits: bit4 = bypass, bit2 = frost | [S1][S4][S5][S2] | F for the request, I for the reply |
| `40A0` | Brink tool calls it "ApplianceCascade" (HEX:4). The unit sends it to other addresses | 2× UIR. Probably the current supply/extract flow setpoints | [S4][S2] | I |
| `40CB 0101` / `40A3 01` | Fan stage as sent by the Brink AirControl / demand control | UIR / UCH + 2 bytes | [S4][S6] | C (Brink only, untested on Wolf) |
| `4091` / `4090` | Reset filter or errors / read error history | UIR / HEX:18 | [S1][S3] | F (`003c40900100 / 12…`) |
| `0704` (broadcast) | eBUS identification | MF (1 byte), ID (5), SW (2), HW (2). Brink fills it non-standardly | [S7][S4] | F |
| `FE01` (broadcast) | eBUS error message | 10-character ASCII text | [S7][S2] | F |
| `0800` (broadcast) | Setpoints sent from one controller to another | D2B boiler setpoint, D2B outdoor temp, D1B forced, status byte, D2B DHW setpoint | [S7] | C |
| `0700` (broadcast) | Date and time | D2B outdoor temp, BTI time, BDA date | [S7] | C |

## Our observations, one by one

- **30→7c `40 22` `01 01` → `00 01`**: the panel (0x30) reads the fan stage. NN=01 and ID=01, and the reply value 0x0001 means **stage 1 = Reduziert**. ebusd's own log shows the same frame in a Wolf system: `303c40220101 / 020002` [S10]. A Wolf forum user quotes the raw form `40220101` [S8]. **[F]**
- **30→7c `40 a1` `00 01 00 01 00 00` → `24 00`**: the panel re-asserts **stage 1** every minute. The first 4 bytes are ULR 0x00010001 = Reduced/Reduziert [S1][S5]. Brink's AirControl sends the same command every ~30 s, and Brink demand mode sends `ff ff ff ff 00 00` instead [S5][S6]. That repeat is why stage writes from ebusd "revert after ~1 min" while a panel is connected [S8]. **[F]**
  - About the reply `24 00`: lukics' CSV puts bypass at bit 4 and frost at bit 2 of the reply. 0x24 has bits 2 and 5 set, which would read as **frost protection active, bypass closed**; bit 5 is unknown. This rests on one unverified CSV line. **[I, low]**
- **77→7d,7e,80..87 `40 a0` `00 64 00 64`, never answered**: this matches the 2017 Wolf CWL-300 trace exactly. That unit (0x37) cycled `40 A0 04 00 32 00 32` through 0x56–0x5E and 0x18 every 5 s with no reply [S2]. The Brink Service Tool lists 40A0 as "ApplianceCascade" [S4]. Likely meaning: the unit broadcasts its flow setpoints (0x64 = 100 m³/h) to possible cascade partners, and none exist. Check it by reading `4022 09/0a`. **[F for the pattern, I for the meaning]**
- **77→fe `07 04` `40 08 11 00 22 02 ff ff ff ff`**: the unit announces its own identity. 0x40 = ENCON [S7]. The rest does not fit the standard layout. The same broadcast appears from 0x37 as `40 08 16 00 22 02 ff fd ff ff` (2017) [S2] and `…400816002202ffffffff` (2024) [S5]. A scan of 0x7C returns `MF=ENCON;ID=  ;SW=-;HW=-` [S8], so ebusd cannot tell device types apart from it. Byte 3 (0x11 here vs 0x16) is unknown. **[F / meaning I]**
- **77→fe `fe 01` "E100      "**: this is the eBUS error-text broadcast [S7]. Other units send "E000" here when fine [S2][S5]. The Brink Excellent 300/400 manual defines **E100 = "Pressure sensor supply fan defective"**, a non-locking fault; checking the red pressure hoses is the suggested fix [S11]. The frame suggested an active E100 fault, but the panel shows no error (maintainer, 2026-12-06), so it is left alone for now; `4090 00` would read the error history. **[F for the frame, I for the Wolf meaning]**
- **f1→fe `08 00` `00 80 33 33 80 00 00 00`**: an eBUS controller-to-controller setpoint message [S7]. Boiler setpoint is 0x8000 (= no value), forced is 0x80 (= no value), status is 00, DHW setpoint is 0. The outdoor field is 0x3333 = 51.2 °C, which is not a real reading (placeholder or no sensor). 0xF1 also shows up as a master in a Wolf CHA + CWL + ISM8 system [S10]. **Which device 0xF1 is remains unknown**: it could be a Wolf controller or gateway module. It is not part of the Brink protocol. **[I]**
- **30→fe `07 00`**: standard date/time broadcast [S7]. So 0x30 is the time-keeping Wolf control (the glass-front panel), matching Wolf systems where 0x30 polls the CWL [S10]. **[I, medium]**

## How to get the temperatures, and how to write the fan stage

1. **Nothing broadcasts or polls the sensor values in our setup.** In 38 min we saw only `4022 01` (stage). In another Wolf system the 0x30 controller does poll `4022 06/07/08/0b/0c/0e/14/15…` [S10], but ours does not. ebusd must poll them itself. That means running **without `--readonly`**, with a free master address such as 0x31 (0x30, 0x77 and 0xF1 are taken).
2. Config: use ebusd-configuration `src/encon/7c..excellent.tsp` [S1]. It is the same content as the 3c file; the archived 3c..excellent.csv is the CSV version. The Brink-made file `7c.Excellent400.csv` also works [S4][S6]. Polls look like `31 7c 40 22 01 07` → `02 HH LL`, then decode as signed big-endian /10. Example: `ebusctl read -c excellent InsideTemperature`, and set a poll priority on the values you want (our CSV uses `r1` for all ten).
3. **Fan stage write**: `40 A1` + `00 0s 00 0s` (ebusd `SetFanMode`, ULR). Per [S8], the Wolf-tested form is `w,,VentilatorbetriebWrite,,,,40a1,,,,ULR,0x0=Feuchteschutz;0x00010001=Reduziert;0x00020002=Normal;0x00030003=Intensiv,,,,,IGN:1`. The panel (0x30) re-sends its own stage every ~60 s, so a written stage only holds if one of these is true [S8][S6]:
   - the panel is disconnected,
   - Home Assistant re-sends the stage periodically,
   - a hard-wired step switch overrides the panel.
   Long-term changes go through `4080 01/02/03/21`, which changes the m³/h for each stage, not the stage itself [S2].
4. Read the result back with `4022 01 01`.

## Open questions

- Is the bypass/frost bit layout of the `40A1` reply (`24 00`) correct? Compare it with `4022 0e` and `4022 16`.
- Does the `40A0` payload equal the `4022 09/0a` setpoints? Change the stage and watch whether 0x64 changes.
- Is E100 a live fault or a stale code? The panel shows no error; `4090` (error history) is unread.
- Which device is master 0xF1, and is its slave 0xF6 answering? This needs an active scan; decide before running one.
- Does a ~2021 Wolf build at 0x7C accept `40CB`/`40A3`? These are only proven on Brink AirControl setups.
- ~~Humidity sign and divisor~~: moot for our unit. Read 2026-12-06: ID `20` = 0.0, ID `21` (humidity boost state) = 2 "SensorNotActive", so there is no RH sensor. ID `04` (type DIP switch) = 28 (`02 00 1c`), not in Brink's table; probably a Wolf-specific value.

## Sources (all opened)

- [S1] john30/ebusd-configuration, ENCON/Brink defs: https://github.com/john30/ebusd-configuration/blob/master/src/encon/7c..excellent.tsp , https://github.com/john30/ebusd-configuration/blob/master/src/encon/_templates.tsp , https://github.com/john30/ebusd-configuration/blob/master/archived/en/encon/3c..excellent.csv , ChangeLog (encon from PR #406): https://github.com/john30/ebusd-configuration/blob/master/ChangeLog.md
- [S2] openHAB "eBUS Wolf CWL300 Ventilation" (2017 frames, lukics CSV): https://community.openhab.org/t/ebus-wolf-cwl300-ventilation/25282 (raw: https://community.openhab.org/raw/25282)
- [S3] dstrigl/ebusd-config-brink-renovent-excellent-300 (README, notes.txt frames): https://github.com/dstrigl/ebusd-config-brink-renovent-excellent-300 ; ebusd-configuration issue #37: https://github.com/john30/ebusd-configuration/issues/37
- [S4] pvyleta/ebusd-brink-hru (Brink Service Tool derived; 40A0/40A1 names): https://github.com/pvyleta/ebusd-brink-hru , https://github.com/pvyleta/ebusd-brink-hru/blob/main/src/ebus_message.py , https://github.com/pvyleta/ebusd-brink-hru/blob/main/ebusd-configuration-known-slave-address/en/7c.Excellent400.csv
- [S5] pvyleta issues with frames: https://github.com/pvyleta/ebusd-brink-hru/issues/2 , https://github.com/pvyleta/ebusd-brink-hru/issues/5 , https://github.com/pvyleta/ebusd-brink-hru/issues/3
- [S6] christiaanderidder/brink-renovent-hru (README, 7c.Excellent400.csv): https://github.com/christiaanderidder/brink-renovent-hru ; ebusd-configuration issue #561: https://github.com/john30/ebusd-configuration/issues/561
- [S7] ebusd-configuration standard broadcasts: https://github.com/john30/ebusd-configuration/blob/master/src/broadcast.tsp , https://github.com/john30/ebusd-configuration/blob/master/src/opdata_inc.tsp , https://github.com/john30/ebusd-configuration/blob/master/archived/en/broadcast.csv
- [S8] dstrigl issue #7 (Wolf CWL 300 Excellent, panel overrides stage, 0x77/0x7C status): https://github.com/dstrigl/ebusd-config-brink-renovent-excellent-300/issues/7
- [S9] ebusd-configuration issue #189 (KWL300 decoded reads): https://github.com/john30/ebusd-configuration/issues/189 ; issue #259: https://github.com/john30/ebusd-configuration/issues/259
- [S10] ebusd-configuration issue #460 + log (Wolf CHA + CWL 2, masters 30/03/f1/37): https://github.com/john30/ebusd-configuration/issues/460 , https://github.com/user-attachments/files/18267568/log_20241228.txt
- [S11] Brink Renovent Excellent 300/400 manual, fault codes: https://manualslib.com/manual/1225595/Brink-Renovent-Excellent-300.html?page=70
