# Changelog

## 0.5.0 (unreleased, beta)

The fan stage control is now a fan entity (`fan.wolf_cwl_ventilation`) instead of a select (breaking:
the select is removed; change automations and cards that use it). Off is stage 0, humidity protection;
33, 66 and 100 % are stages 1 to 3; turning it on without a speed sets stage 1. It shows the chosen
stage at once and goes back if the next reading of the CWL has another one, if none comes for 5 minutes,
or if the action fails; the `fan_stage` sensor still shows readings only. The `requested_option`
attribute is gone. What is sent to the bus has not changed.

## 0.4.1 (unreleased, beta)

CI only, no change in the integration: GitHub Actions updated (`actions/checkout` 7.0.1,
`astral-sh/setup-uv` 10.4.2, the current `home-assistant/actions/hassfest`).

## 0.4.0 (unreleased, beta)

The fan stage can be set (opt-in, systems with an RM-2 wall panel). One change of the fan stage select
writes the stage to the panel, which keeps it, and then to the CWL, which switches at once. The select
shows the stage read from the CWL; `requested_option` holds the chosen one until a later reading
confirms it, and a stage the unit does not keep is logged and listed in diagnostics. No retries.
Needs the new `ebusd/cwl.csv` (write messages `FanStageSet` and `FanStageNow`) and ebusd running with
`--sendretries=0`. Verified on the live unit in both directions between
stages 2 and 3, with the panel in manual mode.

## 0.3.0 (unreleased, beta)

Extract air humidity removed (breaking: the `extract_air_humidity` entity goes away; remove it by
hand). Our CWL has no humidity sensor: read once on the live unit, `40 22` ID `21` (humidity boost
state) answers 2 = sensor not active, and ID `20` reads 0.0, so a 0 % value would be a guess. The CSV
polls nine messages (each about every 90 s). The read phase ran on the live unit: every remaining
value reads back plausibly.

## 0.2.0 (unreleased, beta)

The real ebusd CSV for the CWL (a rebranded Brink Renovent Excellent): ten `40 22` reads that ebusd
polls itself (`r1`), no write messages. Breaking catalog changes, matching what the unit has:
supply- and exhaust-air temperature removed (no such sensors); the single air flow replaced by
supply and extract air flow; the bypass binary sensor replaced by a bypass state sensor
(`bypass_state`: initializing … calibrating); new filter binary sensor (`filter_dirty`). The fan
stage is no longer writable until a write passes a hardware test, so no select is created even with
write mode on. Every value now goes stale after 15 minutes. Remove the old entities by hand.

## 0.1.0 (unreleased, beta)

First version. Reads the Wolf CWL-400 Excellent through ebusd's HTTP cache (no bus traffic):
outdoor, supply, extract and exhaust air temperature, extract air humidity, supply and exhaust fan
speed, air flow, fan stage and bypass state. An opt-in fan stage select (off by default) sends one
`write` command to ebusd's TCP port per change. Config flow with reconfigure, options flow
(poll interval, write mode), redacted diagnostics, en + hu translations. The ebusd message names are a
planned contract (`catalog.py`, `ebusd/`); none is decoded or verified on hardware yet.
