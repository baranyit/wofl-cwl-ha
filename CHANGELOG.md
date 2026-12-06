# Changelog

## 0.1.0 (unreleased, beta)

First version. Reads the Wolf CWL-400 Excellent through ebusd's HTTP cache (no bus traffic):
outdoor, supply, extract and exhaust air temperature, extract air humidity, supply and exhaust fan
speed, air flow, fan stage and bypass state. An opt-in fan stage select (off by default) sends one
`write` command to ebusd's TCP port per change. Config flow with reconfigure, options flow
(poll interval, write mode), redacted diagnostics, en + hu translations. The ebusd message names are a
planned contract (`catalog.py`, `ebusd/`); none is decoded or verified on hardware yet.
