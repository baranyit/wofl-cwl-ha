# Wolf CWL Excellent: controlling the fan stage while a panel re-sends it

Researched 2026-12-06 from public sources only; section 4 (writing to the panel) added 2026-12-12.
No traffic was sent to the bus for this note. It
builds on `wolf-cwl-ebus.md` (command table, addresses). Ratings: **[F]** = shown by a primary
source (frames, logs, manufacturer manual, source code) or by our own capture. **[C]** = someone
reports it, but there are no frames or the source is second-hand. **[I]** = my own inference.

## Short answer

- **The override is real and widely reported.** On Wolf CWL and Brink Renovent Excellent units, the
  wall controller on the eBUS (Wolf BM-2 / BML, Brink Air Control) re-sends its own fan stage with
  `40 A1` as a keep-alive, and the unit follows the latest one. A stage written by ebusd lasts only
  until the next keep-alive. [F: our capture; [S6] frames; [S1][S5][S7] reports]
- **There is also a watchdog without any panel.** A `40 A1` stage falls back to stage 1 after about
  2 minutes if nobody repeats it. Stage 1 is also what the unit runs without a step switch. [F for the
  manual [S10]; C for the 120 s figure [S6], log-backed ~2-3 min on Brink [S3]]
- **What people actually do**, best first for our case:
  1. **Hard-wired step switch input** (RJ12 X2, relay board): it overrides the panel. Reported on
     Wolf and Brink. [C, two independent reports [S1][S5]]
  2. **Re-send `40 A1` periodically** (every 30-60 s, or right after each panel keep-alive): works
     without a panel. With a panel there are brief dips back to the panel's stage. [C [S1][S3][S5][S6][S7]]
  3. **Remove the panel** and re-send, or use `40 CB` (SetFanModeAlt), which holds on newer Brink
     firmware. [C [S1][S2][S7]]. On **our** unit, `40 CB` did not survive the panel's next `40 A1`. [F, ours]
  4. **Change the m³/h of the stage the panel asserts** (`40 80 01/02/03`): persistent, not
     re-sent by the panel. [C [S3]; I for "panel never rewrites it"]
  5. Official Wolf paths (ISM7/ISM8, Wolf Link) set the operating mode through Wolf's own objects.
     On a CWL-2 with BM-2, users still saw the BM-2 win. [C [S14][S15]]
- **Preferred direction since 2026-12-12: set the stage on the panel**, an **RM-2** (slave 0x35,
  "Lüftungsstufe eingestellt", `80 15`, 0-3), instead of fighting its keep-alive. If the panel then
  asserts the new stage itself, one write is enough. **Verified on our unit 2026-12-12**: one write
  moved the panel and the CWL from 3 to 2, and it held. See section 4. [F, ours]
- **No public report links fan-stage writes to a reboot or an error code** on these units. [I, absence of evidence]

## Our hardware facts (2026-12-06, maintainer's capture)

- The wall panel is a Wolf **RM-2** (maintainer, 2026-12-12). [F]
- 2026-12-12, RM-2 in **manual mode**: the maintainer changed the stage on the panel from 2 to **3**.
  ebusd's cache then showed `FanStage` 3 in all 14 samples from 11:58:48 to 12:05:19, with fans at about
  3300 rpm and flows of about 245 (supply) and 187 m³/h (extract). So the CWL follows the panel's
  stage, intensive included, and holds it. [F]
- Panel at master **0x30** sends `30 7c 40 a1 06 00 01 00 01 00 00` (stage 1 = Reduziert) about
  every **60 s**. It also reads the stage with `30 7c 40 22 01 01`. [F]
- ebusd at master **0x31** sent `31 7c 40 cb 04 01 01 00 02` (ebusd `SetFanModeAlt`, stage 2 =
  Normal). The CWL ACKed with reply `02 00 02`. Fans ramped up (extract air flow 98 → 128 m³/h).
  Within about **2 s** of the panel's next `40 A1`, the unit went back to stage 1. [F]
- The CWL (master 0x77, slave 0x7C) broadcasts `77 fe 07 04 …` (identification) and an error text
  `E100` (`fe 01`) every 10 minutes. [F]. A Brink 300 log shows the same 10-minute rhythm for its
  `07 04` broadcast (19:54:01 → 20:04:10) and an `E000` text [S3]. [F]
- The reply `02 00 02` echoes the requested stage (0x0002). [I]

## 1. Confirmations of the panel override

| Who / unit | Panel | Observation | Source | Rating |
|---|---|---|---|---|
| Wolf CWL-300 Excellent | Wolf wall control | Stage set by ebusd reverts "after a few seconds, perhaps up to a minute". Disconnecting the panel fixed it. | [S1] | C |
| Brink/Wolf (hvorragend) | "master remote control" | Panel "is flooding the bus", "every 5 seconds". A step switch has higher priority than the panel. | [S1] | C (our panel repeats every 60 s, not 5 s) |
| Brink Excellent 400 | Brink Air Control (≈ Wolf BML) | Panel at master 0x01 re-sends `01 7C 40 A1 06 00 03 00 03 00 00` every 30 s. On a manual change it also sends `40 A3 04 01 0s xx xx`. Panel "overrides the fan setting after some time (up to half a minute)". | [S6] | F (frames) |
| Brink Excellent 400 | Air Control | Standard mode: `40 A1` with the panel's stage every ~30 s. Demand modes: `40 A1` with `FF FF FF FF` plus `40 A3 02` (CO2 flow) every ~30 s, which puts the unit back to Auto. | [S5] | F (logs, CSV notes) |
| Wolf CWL-400 | Wolf BM-2 | Without the panel, the unit "switches back to level 1 exactly after 120s". Workaround: set the level every 60 s. | [S6] | C |
| Wolf CWL-2-400 (different family) | BM-2 + Wolf Link Home / ISM8 | With the BM-2 plugged in, settings made through ioBroker were "often changed back after a short time". The user unplugged the BM-2. | [S15] | C |
| Wolf CWL Excellent | BM-2 manual | BM-2 offers for a CWL Excellent: automatic mode (time program), temporary humidity protection, reduced, standard, temporary intensive (with start/end). "Parallel operation in conjunction with a BML is not possible." | [S13] | F (manual) |

## 2. Workarounds in detail

### 2.1 Periodic re-send of `40 A1`

- **Without a panel**: works on Wolf and Brink.
  - Wolf CWL-400: every 60 s, "like a normal poll". It had been running for a week. [S6] **[C]**
  - Wolf CWL-300 Excellent: Node-RED re-sends every 60 s. "The machine sets again the default value
    automatically if no other value is set every minute or so." [S1][S7] **[C]**
  - Brink Excellent 300 with no panel on the bus (masters 0x37 and ebusd only): `VentilatorMode`
    written at 19:55:36, read back Normaal at 19:57:29, back to Minimaal at 20:00:05. Fix: an HA
    automation re-selects the current mode every 30 s. [S3] **[F log, C fix]**
  - Excellent 300 (badi19): `40 A1` returns to default "after some time", panel plugged in or not. [S2] **[C]**
- **With a panel on the bus**: partly works, with side effects.
  - Brink Air Control in standard mode: send your own `40 A1` right after each panel keep-alive.
    "This works OK for the ventilation mode, sometimes with a minor delay where you hear the flow
    slightly reducing". [S5 issue #2] **[C]**
  - Sending your own keep-alive more often than the panel does **not** reset the panel's timer; the
    panel keeps sending. [S5 issue #2] **[C]**
  - In Brink demand (CO2) mode, re-sending even every second loses to `40 A3 02`. [S4][S5] **[C]**
- **Timing for our bus** [I]: the panel repeats every ~60 s and the CWL followed it within ~2 s. A
  "chaser" write right after each panel `40 A1` leaves a dip of a few seconds per minute, plus
  ramp time. A Brink firmware project measured the airflow response to a mode change starting within
  about 5-6 s [S9]. ebusd can show when the panel last sent: define the panel's `40 A1` as a message,
  and ebusd caches what other masters write. Brink users see `received write … QQ=01` lines for
  Air Control frames [S5]. This needs no extra bus traffic.
- **Conflict with this project** [I]: a periodic or chasing write is an automatic, repeated write.
  It breaks invariants 2 and 3 in `AGENTS.md` (no automatic writes; one write per user action, no
  replay). Adopting it would need an explicit maintainer decision.

### 2.2 `40 CB` (SetFanModeAlt) instead of `40 A1`

- ebusd-configuration defines `SetFanModeAlt` as `40 CB 01 01` + UIR, with the note "Does not reset
  after one minute with Sky300 with latest SW; this message is sent by Brink AirControl wall panel".
  `SetFanMode` (`40 A1`) is "Temporary settings which resets after few minutes". [S8] **[F for the defs]**
- Brink Sky 300: `40 CB` "stays on for hours, perhaps forever". [S7] **[C]**
- Brink Excellent 300 (badi19): `40 CB` works and "behaves like the air control combined with our
  4 option manual switch". The unit runs at the highest stage requested, except that holiday
  mode (0) on any source cannot be overruled. Possibly only on newer firmware. [S2] **[C]**
- Brink Excellent 300 (RogMoe): `40 CB` "does NOT influence the Brink in any way". [S3] **[C]**
- Brink Excellent 400 with Air Control: neither `40 A1` nor `40 CB` had an effect at first, even with
  the panel disconnected. That setup was in demand mode. [S4] **[C]**
- A standalone Brink firmware (Excellent 300/400) exposes only `40 CB` for the fan mode in its safe
  API, one write plus readback, never repeated. It uses exactly our frame layout,
  `40 cb 04 01 01 00 0s`. [S9] **[F code]**
- **Our unit**: `40 CB` stage 2 was accepted and acted on, then lost to the panel's `40 A1` stage 1
  within ~2 s. So "highest wins" does **not** hold against the Wolf panel's `40 A1` here. [F, ours]

### 2.3 Panel settings that stop the re-send

- No source documents a BM-2 setting that stops the `40 A1` keep-alive. The BM-2 modes for a CWL
  Excellent are automatic/time program, temporary humidity protection, reduced, standard and
  temporary intensive. [S13] **[F menu, I for "no off mode"]**
- Brink Air Control in demand modes stops asserting a stage: it sends `40 A1 FF FF FF FF`. But it
  then drives the unit with `40 A3`, which is worse for overrides. [S5] **[F]**
- Through the BM-2 menu, temporary intensive ventilation and humidity protection take a start and an
  end time. [S13]. The same holds via ISM8 object 149. [S14] **[C]**

### 2.4 Removing or replacing the panel

- Works (Wolf CWL-300 Excellent [S1]; Brink [S4] "I can reliably control the fan mode … without it
  switching back"), but:
  - `40 A1` still needs a re-send because of the ~2 min watchdog (2.1). Without a switch the unit
    falls back to **stage 1**: "Ist kein Stufenschalter angeschlossen, läuft das Gerät immer auf der
    Stufe 1." [S10 §7.1] **[F manual]**
  - Stage 0 (Feuchteschutz) set over eBUS returned to Reduced after a few minutes, even with the
    wall control unplugged. [S1] **[C]**
  - The panel's other jobs go with it: the time broadcast (`07 00`), the time program, and anything
    else the panel runs [I]. Brink users lose demand/CO2 control [S5].
- Without the panel, `4022 01 01` is no longer polled by anyone, so ebusd must poll it itself. [S4] **[C]**

### 2.5 Emulating the panel or writing to it

- **Sending as 0x30 while the panel is present**: no public report. Two masters with the same
  address collide in arbitration. This project's history includes reboots after an address clash
  with the factory panel. **Do not.** [I, plus `AGENTS.md` hardware notes]
- **Answering as the panel / replacing it with ebusd at 0x30**: no report found. [—]
- **Writing to the panel**: the BM-2's slave address would be 0x35 (eBUS slave = master + 5) [I].
  For Wolf heating, writes to the BM-2 at 0x35 worked where writes to the boiler did not [S19] **[C]**.
  The ventilation registers of the BM-2 and the RM-2 have public definitions: see section 4. [F for the definitions]
- **Wolf gateways**: the ISM8 exposes object 149 "CWL Betriebsart" read/write (0 Auto, 1 Minimum,
  2 Reduziert, 3 Normal, 4 Intensiv) and 163 "CWL Lüftungsstufe" read-only [S14] **[F binding docs]**.
  A KNX user sets stages via object 149. Humidity protection and intensive need start/end times
  first, and time-limited stages fall back to the previous stage [S14] **[C]**. For a CWL Excellent the
  ISM7e (Wolf Link pro) is named as the interface, or the ISM7i if a BM-2 is present [S20] **[C]**.
  A Brink user suspects an ISM7 or Brink Home module overrides the room controller, but never
  verified it [S5 issue #2] **[C, speculative]**. Sniffing an ISM7's frames would reveal the message. [I]

### 2.6 Hard-wired inputs

- **Step switch on RJ12 (X2)**: Wolf manual §5.5.2/§11.2 (3/4-way switch, RF remote, 4-way boost:
  stage 3 for <2 s gives 30 min boost) [S10][S11] **[F]**.
  - Priority: "The step switch has a higher priority than the master remote control … it doesn't
    matter what the master remote says" [S1] **[C]**. Brink: the 3-way switch and RF remote "directly
    override the HRU which then ignores the commands over eBUS" [S5] **[C]**. badi19 instead
    describes "highest setting wins" between `40 CB` and the switch [S2] **[C]**.
  - Wiring (Wolf CWL 300 Excellent): "Alles offen -> Stufe 1". Closing the stage 2 or stage 3 contact
    selects that stage, and closing "Aus" gives stage 0. A 2-channel actuator is enough. Do not mix in
    actuator channels that switch 230 V [S16] **[C]**. Brink: ESP12F 2-relay board on RJ12 with
    ESPHome, used for overrides while eBUS stays for reading [S5] **[C]**. One user's relay board
    "went mad" once plugged into RJ12, and the fan went to high. The cause was unresolved [S5 issue #1] **[C]**.
- **Contact input X15-1/2 (and X15-3/4 as input 2)**: step 18 = 1, and steps 19/20 set the
  supply/extract fan while the contact is closed: off, 50 m³/h, stage 1, 2, 3, step switch, maximum,
  no action. The display shows "CN1". Input 1 "hat immer Vorrang" over input 2 [S10 §11.7][S11 §11.7]
  **[F manual]**. How it ranks against the eBUS panel is **not documented**. [—]
- **0-10 V input X15-3/4** (factory: 0-10 V): Brink 300 controlled stepless 50-300 m³/h with an
  MDT 0-10 V actuator [S16] **[C]**. Another user says it only acts within the current stage [S17]
  **[C, conflicting]**.
- Readbacks exist: `4022 05` Perilex, `4022 06` switch position, `4022 1b/1c` contact 1/2 [S8] **[C]**.

### 2.7 Brink `40 A3` (demand control)

- `40 A3 01 0s xx xx` sets holiday/reduced/normal/high; the trailing bytes "don't seem to matter"
  (Excellent 400) [S4] **[C]**. On a Sky 300 the unit ignored it without the panel's trailing bytes [S4] **[C]**.
- `40 A3 02 00 00 nn` (nn = m³/h from CO2) puts the unit into Auto and beats any repeated stage
  write [S4][S5] **[C]**.
- Our panel was not seen sending `40 A3` in our captures (only `40 A1`, `40 22`, `07 00`) [I from our
  capture]. Untested on Wolf.

### 2.8 Changing the m³/h per stage (`40 80 01/02/03`, stage 0 = `21`)

- "All values set through 'PBSB 4080' are persistent". The panel does not flood the bus with them
  [S3, pvyleta] **[C]**. The reporter confirmed it after first using values off the 5 m³/h grid:
  "All values stick, accept VentilatorMode" [S3] **[C]**. In the log, the off-grid 131 was not applied
  (still 130 on readback). [S3] **[F log]**
- Ranges: stage 1-3 50-400 m³/h on the 400, step 5; stage 0 0 or 50 [S8] **[C]**. Wolf manual: stage 1 <
  stage 2 < stage 3, "Falls eine der obigen Bedingungen nicht erfüllt wird, wird automatisch die
  Luftmenge der übergeordneten Stufe eingestellt" [S10 §6.3 note] **[F manual]**.
- A Brink firmware allows bounded writes of these values (50-400, step 5) [S9] **[F code]**.
- **Idea for our setup** [I]: leave the panel's stage alone and change the flow of the stage it asserts
  (today stage 1, `4080 01`), keeping stage 1 < stage 2. This is one write per user action and does
  not fight the keep-alive. Caveats: the panel's time program may move to another stage; the value
  survives and changes the meaning of "Reduziert" for everyone.
- **EEPROM wear**: no source says how these are stored or how many writes they survive. [—]

### 2.9 Modbus (Brink Connect / Wolf "CWL Excellent Modbus Schnittstelle")

- Brink Connect: an interface on the I2C connector X4 (not eBUS). Needs a UWA board with software
  ≥ S1.06.06. To control, set register 6013 = 4 ("Ventilation flowrate as per Modbus"), then write
  the flow to 6001 (steps of 5 m³/h). "It is not possible to use a control unit, humidity sensor or
  multiple switch in combination with a Brink Connect interface" (when controlling). After a mains
  loss, 6013 and the flow must be set again [S12] **[F manual]**.
- Wolf CWL Excellent: a "Modbus extension" was needed; register addresses were one lower than
  documented; with Modbus in use the external display unit stopped working [S17] **[C]**. Wolf's own
  PDF link is dead [S21]. One user reports a reliable Modbus setup via an RS485 converter (model
  unclear) [S20] **[C]**.

## 3. Reboots, error codes, bus problems

- No report found of a reboot or a new error code caused by `40 A1`, `40 CB`, `40 A3` or `40 80`
  writes on a CWL Excellent or Renovent Excellent. [—]
- Seen: an occasional poll failure `ERR: wrong symbol received` during heavy polling [S3] (ordinary
  bus noise) **[F log]**. One relay board on RJ12 misbehaved [S5 issue #1] **[C]**. A Brink unit that is
  alone on the bus needs step 09 (eBus address) = 0 (master), "otherwise you get no bus voltage" [S9 HA post] **[C]**.
- The Brink command set includes destructive messages: `40 FF` FactoryReset and `40 91` reset
  notifications [S5 CSV]. A writable catalog must never include them. [I]
- Our `E100` broadcast predates these writes; nothing links it to them. [I]

## 4. Setting the stage on the panel (RM-2, 0x35)

The read of `CC8015` is verified on our unit (2026-12-12, 4.5). A write of `80 15` works (2026-12-12, 4.5).

### 4.1 The registers

From the parameter list of Wolf's own app [S22]. `read_command` is the ID of a `50 22` read, and the
last two bytes are the telegram number, little-endian (10127 = 0x278F → `8F 27`). Values are 16 bit.

| Device in the list | Parameter (PTID) | ID | Access | Values |
|---|---|---|---|---|
| BM-2 | Programmwahl Lüftung (220036) | `CC8F27` | read/write | 1 Auto, 2 Reduzierte Lüftung, 3 Nennlüftung, 4 Feuchteschutz |
| BM-2 | Programmwahl Lüftung (220135) | `CC8F27` | read/write | the same without 4 |
| BM-2 | Programmwahl Lüftung SmartHome (220142) | `CC8F27` | read only | as 220036 |
| BM-2 | Status Lüftung (220041) | `CCC527` | read only | 0 Feuchteschutz, 1 Reduziert, 2 Nennlüftung, 3 Intensiv |
| BM-2 | Anforderung Lüftung (220040) | `CCC427` | read only | 0-10, the reason for the current stage (automatic on/off, temporary intensive, SmartHome, …) |
| BM-2 | Zeitweise Intensivlüftung (220037) | `CCB627` | read/write, "TimedFunction" | 0 off, 1 on |
| RM-2 | Programmwahl Lüftung (400042) | `CC8F27` | read/write | **0 Auto, 1 Manuell** |
| RM-2 | Lüftungsstufe eingestellt (400043) | `CC8015` | read/write | 0-3 = the stage |

All of this is **[F]** for the list; which variant (220036, 220135, 220142) applies is decided by
conditions that the list names (`C_3166`, `C_3167`, `C_3092`) but does not define. So humidity
protection may not be selectable, and with a SmartHome setup the program may be read-only. [I]

The BM-2 rows are kept for comparison only: `CC8F27` has **different values** on the two panels, so
the BM-2 list must not be used for ours. The RM-2 parameters also have conditions that the list names
but does not define (`C_3285` for the stage, `C_2863` for the program).

### 4.2 How the RM-2 behaves

From the RM-2 manual [S27]:

- **Manual**: the chosen stage stays until someone changes it. [F]
- **Auto**: the time program switches between nominal (on) and reduced (off); the factory times are
  6:00 and 22:00. A stage changed by hand holds only until the next switching time. [F]
- The panel lets the user choose levels 0 to 3 with +/-. The pages read name no time limit for 0 or 3. [F]
- Without a BM/BM-2 on the bus the RM-2 is the controller itself; with one it is a remote control. [F]

So the stage register alone covers the request ("only the stage"), intensive included. In Auto, the
next switching time takes the stage back; that is the panel's normal behaviour. Writing the program
register (`CC8F27`) is not needed. That a write over eBUS acts like a press on the panel is an
assumption. [I]

### 4.3 Read and write format

- Read: `50 22` to 0x35 with the 3-byte ID, reply 2 bytes little-endian. First byte `CC` [S22][S24] or
  `00` [S23]; both are in use. [F]
- Write, RM-2: `50 23` with `00` + telegram + the 16-bit value, no suffix. The only public RM-2
  definitions do this for two heating parameters and mark them as working [S24]. **[C]** For the
  stage it is `31 35 50 23 05 00 80 15 0s 00`, verified on our unit (4.5). **[F, ours]**
- Write, BM-2: `50 23` with `CC` + telegram, the value, then the fixed bytes `5D 01 00 00` [S23]. A
  raw log shows the Wolf gateway and ebusd sending the same data bytes to slave 0x85, and the new
  value read back [S25]. **[F for the BM-2]** For our stage it would be
  `31 35 50 23 09 CC 80 15 0s 00 5D 01 00 00`. **[I]** Not needed and not tried.
- A Weishaupt room unit with related commands ACKed every write variant and ignored all of them
  [S25]. An ACK is therefore no proof; only a readback and the CWL's reaction are. [F for the report]

### 4.4 ebusd answers such a write with an error and sends it three times

- Seen on a BM-2 and on our RM-2 (4.5). The panel ACKs the write but sends no slave response, which ebusd requires. ebusd reports
  `ERR: read timeout` although the panel took the value. [S23][S25] **[F log]** The issue was open on
  2026-12-12, with no option in ebusd for writes without a response. [S25]
- ebusd repeats a failed send: `--sendretries`, default **2** [S26]. The log in [S25] shows the same
  write **three times** within 0.8 s. **[F]** On the bus that would be a repeat nobody asked for
  (`AGENTS.md`, invariant 3), even though the integration sends one command.

Consequences for this project [I]:

1. ebusd runs with `--sendretries=0`. It applies to `read` and `write` commands; polls were never
   retried in our log, with the default either.
2. For the panel's write, `ERR: read timeout` means "sent, outcome unknown". Every other error means
   that the frame did not go out completely. Only a later cached value confirms the stage (4.6).
3. The RM-2 needs no suffix (4.5). If a panel did, it should be a constant field in the CSV, so that
   the command stays one plain token: ebusd fills a constant by itself [S26], whereas the value list
   in [S23] needs `value;W`, which `write_command` rejects.

### 4.5 What has to be shown, in this order

1. **Done 2026-12-12**, without extra bus traffic: a stage chosen by hand on the panel (3, manual mode)
   reached the CWL and held for more than 6 minutes, as seen in ebusd's cache.
2. **Done 2026-12-12**, with approval: one read, `31 35 50 22 03 CC 80 15` → `02 03 00`, so 3, the
   stage set on the panel. One request, no error; the unit ran on undisturbed for the next 7 minutes.
   The panel's keep-alive carried the same stage (`30 7c 40 a1 06 00 03 00 03 00 00`). [F]
   ebusd only sends a read it has a definition for (`read -h` looks the message up too; `read -def`
   needs `--enabledefine`) [S28], so this used a plain `r` line (not `r1`, never polled) in a
   separate test CSV and an ebusd restart, which also set `--sendretries=0`.
3. With `--sendretries=0` in place: one approved write (`tests/hardware/test_write_fan_stage.py`), at least 5 minutes of observation, then the original
   stage restored by a second approved write. Not close to a switching time of the time program.

   **First attempt 2026-12-12, inconclusive**: `31 35 50 23 05 00 80 15 02 00` broke off after the
   first four bytes (`31 35 50 23`, then a SYN), and ebusd answered `ERR: SYN received`. The frame had
   no data and no CRC, so the panel could not take it; the stage stayed 3 and the unit ran on
   undisturbed. It was not repeated. [F]
   Such breaks are normal on our WiFi link: in two log files 349 of 11353 polls failed (3.1 %), about
   half of them with `SYN received`. [F] With `--sendretries=0`, a user's write will fail as often,
   perhaps more because the frame is longer [I]. `ERR: SYN received` means "not sent completely":
   once the frame is out, ebusd turns a missing answer into `ERR: read timeout`
   (`protocol_direct.cpp`, `setState`) [S26]. [F]

   **Second attempt 2026-12-12, success**: the same frame went out once and completely, at 12:11:15
   (`>31355023050080150200ab<00`): the RM-2 ACKed it and sent no response, so ebusd answered
   `ERR: read timeout`. The panel's next `40 A1`, 42 s later, carried stage 2
   (`30 7c 40 a1 06 00 02 00 02 00 00`), and so did every later one. `FanStage` read 2 from then on until
   the end of the 5-minute test; supply air flow fell from 245 to about 195 m³/h. No reboot, no lost
   signal. [F]
   So the short format (`00` + telegram + value, no suffix) is right for the RM-2, an eBUS write acts
   like a change on the panel in manual mode, and the CWL follows with the next keep-alive, up to
   about a minute later. Auto mode is untested.

### 4.6 What the integration does

Decided by the maintainer on 2026-12-12: the stage has to change at once, not with the panel's next
message. One user action therefore sends the panel's write (4.3) and, only if that went out, `40 CB`
to the CWL (2.2). `40 CB` alone is undone by the panel; with the panel already on the same stage there
is nothing to undo. [F, below]

A reading of the new stage right after that proves only `40 CB`. Whether the panel took its write shows
only in a reading after its next `40 A1`, so the integration waits for one at least 75 s later.

**Verified 2026-12-12**, through the integration's write path (`tests/hardware/test_write_fan_stage.py`),
panel in manual mode: 2 → 3 at 13:41:35 and 3 → 2 at 13:46:52. The panel's write
(`>31355023050080150300..<00`) and the CWL's (`>317c40cb0401010003..<00020003..>00`) were 0.2 s apart.
After 2 → 3, the supply air flow rose from 212 to 238 m³/h within 30 s, while the panel's next
`40 A1` came only after 54 s. It carried the new stage, as did all later ones, and both stages held for
the 5 minutes watched. No reboot, no lost signal. Stages 0 and 1 and the panel's Auto mode were not
tried. [F]

## Open questions

- Does the RM-2 also run the heating? If yes, removing it is not an option.
- In the RM-2's Auto mode, does a written stage hold until the next switching time, like one chosen on
  the panel?
- Does the RM-2 keep sending `40 A1` in every mode (automatic vs fixed reduced)? Does the stage it
  sends follow its time program? Watch `40 A1` while changing RM-2 modes (passive only).
- Does the CWL watchdog (~120 s fallback to stage 1) apply to `40 CB` on our firmware, with the panel
  unplugged? Our software version (`4022 00`) is unknown; Brink suggests `40 CB` hold depends on it.
- Step switch vs panel: does a closed switch contact override permanently (level) or only on change
  (edge)? Is it "switch wins" [S1][S5] or "highest wins" [S2]?
- Does contact input 1 (steps 18-20) override the panel's `40 A1`? This is testable with no bus
  traffic, by changing settings on the unit's own display.
- Does `4080 01` survive a power cycle on our unit, and does the BM-2 ever rewrite it (e.g. from its
  "Fachmannebene Lüftungsgerät")? What is the EEPROM endurance?
- What frames does an ISM7/ISM8 send to set "CWL Betriebsart", and to which address (CWL 0x7C or
  BM-2 0x35)?
- Did ebusd's `40 CB` ACK reply `02 00 02` carry meaning beyond an echo?

## Searched without useful hits

FHEM forum (no CWL fan-stage thread found), Tweakers (fetch blocked; referenced via [S5]),
haustechnikdialog.de, mikrocontroller.net, ebusd discussions (only [S19]), Wolf BM-2 installer manual
(download links dead or blocked).

## Sources (all opened unless noted)

- [S1] dstrigl/ebusd-config-brink-renovent-excellent-300 issue #7 (Wolf CWL 300 Excellent, panel override, step switch, 60 s Node-RED re-send): https://github.com/dstrigl/ebusd-config-brink-renovent-excellent-300/issues/7
- [S2] same repo, issue #15 (badi19: `40 CB` vs `40 A1`, highest-wins, holiday exception): https://github.com/dstrigl/ebusd-config-brink-renovent-excellent-300/issues/15
- [S3] pvyleta/ebusd-brink-hru issue #2 (RogMoe log, 2-3 min revert without panel, 30 s re-send, 4080 persistence, step 5): https://github.com/pvyleta/ebusd-brink-hru/issues/2
- [S4] pvyleta/ebusd-brink-hru issue #5 (`40 A3 01/02` tests, demand mode beats 1 s re-sends, panel removed works): https://github.com/pvyleta/ebusd-brink-hru/issues/5
- [S5] christiaanderidder/brink-renovent-hru: README "Known Issues": https://github.com/christiaanderidder/brink-renovent-hru ; CSV with `40A1`/`40A3` notes, `40FF`, `4091`: https://github.com/christiaanderidder/brink-renovent-hru/blob/main/ebusd/config/7c.Excellent400.csv ; issue #2 (chaser re-send, keep-alive timer): https://github.com/christiaanderidder/brink-renovent-hru/issues/2 ; issue #1 (relay board): https://github.com/christiaanderidder/brink-renovent-hru/issues/1
- [S6] openHAB "eBUS Binding" thread, posts #330-#347 (Air Control frames every 30 s, `40 A3` on change; Wolf CWL400 + BM-2 "level 1 exactly after 120s", 60 s re-send): https://community.openhab.org/t/ebus-binding-3-x-3-4-0-3-9-9/88770/333 , https://community.openhab.org/t/ebus-binding-3-x-3-4-0-3-9-9/88770/344 , https://community.openhab.org/t/ebus-binding-3-x-3-4-0-3-9-9/88770/345 (raw: https://community.openhab.org/raw/88770)
- [S7] Home Assistant community "Brink Home or eBus integration…" posts #20, #29, #31: https://community.home-assistant.io/t/brink-home-or-ebus-integration-for-connection-with-brink-renovent-excellent/231313/20 , …/29 , …/31
- [S8] ebusd-configuration `SetFanMode`/`SetFanModeAlt`: https://github.com/john30/ebusd-configuration/blob/master/src/encon/7c..excellent.tsp ; pvyleta CSV (ranges, input modes, readbacks): https://github.com/pvyleta/ebusd-brink-hru/blob/main/ebusd-configuration-known-slave-address/en/7c.Excellent400.csv
- [S9] Tuk67/brink-local-ebus-homey write catalog: https://github.com/Tuk67/brink-local-ebus-homey/blob/HEAD/include/BrinkWriteCatalog.hpp ; HA thread (announcement, 5-6 s response; LordRednas step 09): https://community.home-assistant.io/t/local-brink-excellent-300-400-control-over-ebus-using-an-esp32-c3/1024661
- [S10] Wolf CWL-300/400 Excellent Montage- und Bedienungsanleitung, Art.-Nr. 3063041_201802 (§5.5.2-5.5.3 step switch / BM-2 on eBus, §6.3 stage limits, §7.1 "immer auf der Stufe 1", §11.7 contact inputs, settings table steps 8/9/45): https://www.luftbude.de/media/bd/6f/02/1682354273/wolf-cwl-300-400-montageanleitung.pdf
- [S11] Brink Renovent Excellent 300/400 installation instructions 612054 (EN; §5.5.2, §11.3 cascade step 9, §11.7 contact input): https://www.brinkclimatesystems.nl/documenten/renovent-excellent-300-400-612054-en.pdf
- [S12] Brink Connect manual 611885 (Modbus, 6013 = 4, 6001, exclusivity, power-loss note): https://www.brinkclimatesystems.nl/documenten/brink-connect-manual-nl-gb-de-fr-611885.pdf
- [S13] Wolf BM-2 operating instructions for the user, ch. 12 "Ventilation unit status page" (p. 19): https://www.manualslib.com/manual/1479513/Wolf-Bm-2.html?page=19
- [S14] openHAB ISM8 binding (objects 149/163): https://www.openhab.org/addons/bindings/ism8/ ; knx-user-forum "Wolf CWL Excellent und Feuchte bzw CO2 Sensor" (object 149, start/end times): https://knx-user-forum.de/forum/öffentlicher-bereich/gebäudetechnik-ohne-knx-eib/1296081-wolf-cwl-excellent-und-feuchte-bzw-co2-sensor
- [S15] ioBroker "Wolf ism8i funktioniert nicht mit CWL-2 ?" (BM-2 reverts gateway settings; posts 883355, 907514, 607161, 842740): https://forum.iobroker.net/topic/35322/wolf-ism8i-funktioniert-nicht-mit-cwl-2
- [S16] knx-user-forum "Wolf CWL 300 Excellent mit openHAB steuern" (relay wiring of the step switch): https://knx-user-forum.de/forum/supportforen/openhab/1500123-wolf-cwl-300-excellent-mit-openhab-steuern ; "Wolf CWL 300 Excellent" (0-10 V, Plus board): https://knx-user-forum.de/forum/öffentlicher-bereich/knx-eib-forum/knx-einsteiger/914286-wolf-cwl-300-excellent
- [S17] loxforum "Zentrale Lüftungsanlage CWL der Firma WOLF integrieren" (Modbus extension, register offset, 0-10 V within stage): https://www.loxforum.com/forum/hardware-zubehör-sensorik/43445-zentrale-lüftungsanlage-cwl-der-firma-wolf-integrieren (and /page2)
- [S18] openHAB "eBUS Wolf CWL300 Ventilation" (lukics `w_volstufe` 4080 writes; BM-2 coexistence question unanswered): https://community.openhab.org/t/ebus-wolf-cwl300-ventilation/25282
- [S19] ebusd discussion #779 (Wolf: writes accepted by the BM-2 at 0x35): https://github.com/john30/ebusd/discussions/779
- [S20] simon42 community "Zentrale Lüftungsanalge" (ISM7e for CWL Excellent; Modbus via RS485): https://community.simon42.com/t/zentrale-lueftungsanalge/22260
- [S21] openHAB "Possibilities to integrate Wolf ventilation unit CWL 300" (Wolf Modbus PDF link, now unreachable): https://community.openhab.org/t/possibilities-to-integrate-wolf-ventilation-unit-cwl-300/116971
- [S22] `wolf.json`, the parameter list of Wolf's app, posted in ebusd discussion #779 (2025-08-19): https://github.com/john30/ebusd/discussions/779#discussioncomment-14156249 , file https://github.com/user-attachments/files/21865875/wolf.json
- [S23] Ces1254/Wolf_ebusd_config (BM-2 as master 0x30, slaves 0x35 and 0x85; write structure, `ERR: read timeout`): https://github.com/Ces1254/Wolf_ebusd_config/blob/fc19f0fd5927a284d6710a6f6d79ec1a6566c1d1/README.md and `wolf/35..bm.csv`
- [S24] andrelung/ebusd-conf_wolf-cgu-2k-18_wolf-rm-2 (RM-2 at 0x35): https://github.com/andrelung/ebusd-conf_wolf-cgu-2k-18_wolf-rm-2/blob/ea4a5da5cd53a70b73ebfeacf7f6de2ff82e090a/encon/rm-2.csv
- [S25] ebusd issue #1696 "Writing data to a Wolf BM-2 controller" (raw log with three sends, Wolf gateway frame, Weishaupt report of 2026-10-10): https://github.com/john30/ebusd/issues/1696
- [S26] ebusd 26.1 source: `--sendretries` in https://github.com/john30/ebusd/blob/26.1/src/ebusd/main_args.cpp , the retry loop `ProtocolHandler::sendAndWait` in https://github.com/john30/ebusd/blob/26.1/src/lib/ebus/protocol.cpp , `ConstantDataField` in https://github.com/john30/ebusd/blob/26.1/src/lib/ebus/data.cpp , the error of an unanswered frame in https://github.com/john30/ebusd/blob/26.1/src/lib/ebus/protocol_direct.cpp
- [S27] Wolf RM-2 / RM-2 Wireless installation and operating instructions 3066510_202108 (EN; §8.5 p. 30 program selection ventilation, §8.6.3 p. 34 time program, p. 8 and 19 function detection; read as page text, some pages incomplete): https://www.manualslib.com/manual/2527381/Wolf-Rm-2.html?page=30
- [S28] ebusd 26.1 source, `MainLoop::executeRead`: https://github.com/john30/ebusd/blob/26.1/src/ebusd/mainloop.cpp
