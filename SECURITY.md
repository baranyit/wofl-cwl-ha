# Security policy

## Supported versions

The project is in beta (0.x). Only the latest release receives security fixes.

## Reporting a vulnerability

Please report vulnerabilities **privately** through GitHub:
[Report a vulnerability](https://github.com/baranyit/wofl-cwl-ha/security/advisories/new)
(repository **Security** tab, **Report a vulnerability**). Do not open a public issue or pull request
for a security problem.

Useful details: affected version, what an attacker needs (network position, access to Home Assistant),
the impact, and steps to reproduce. This is a maintenance-mode, single-maintainer project: expect an
acknowledgement within about a week and a fix or a mitigation plan as soon as practical.

## Scope

In scope: the integration code in `custom_components/wolf_cwl`, including the ebusd HTTP and TCP
clients, the opt-in write path, diagnostics redaction, the ebusd CSV in `ebusd/`, and the CI workflows.

Out of scope: vulnerabilities in ebusd, the eBUS adapter firmware, the Wolf unit or Home Assistant
itself (report those to their maintainers or vendors). Note that ebusd's HTTP and TCP ports have no
authentication: keep them on a trusted network.

## Handling addresses

Never post real ebusd or adapter addresses or full diagnostics dumps in an issue, a pull request or
a report. The ebusd address lives only in the Home Assistant config entry; diagnostics redact the
host, and the repository and tests contain only documentation addresses (192.0.2.x).
