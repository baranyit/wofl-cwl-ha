"""Constants shared by the core and the Home Assistant layer. No Home Assistant imports."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "wolf_cwl"
DEFAULT_NAME: Final = "Wolf CWL"
DEVICE_MANUFACTURER: Final = "Wolf"
DEVICE_MODEL: Final = "CWL-400 Excellent"

CONF_HTTP_PORT: Final = "http_port"
CONF_TCP_PORT: Final = "tcp_port"
CONF_POLL_INTERVAL: Final = "poll_interval"
CONF_WRITE_ENABLED: Final = "write_enabled"

# ebusd defaults: --httpport has no default (we use 8080 in our setup), --port is 8888.
DEFAULT_HTTP_PORT: Final = 8080
DEFAULT_TCP_PORT: Final = 8888

# Polling only reads ebusd's cache (no bus traffic), so it can be frequent.
DEFAULT_POLL_INTERVAL: Final = 30
MIN_POLL_INTERVAL: Final = 10
MAX_POLL_INTERVAL: Final = 600

HTTP_TIMEOUT: Final = 10.0
TCP_TIMEOUT: Final = 10.0

# The panel re-sends its own stage about every 60 s. Only a value read from the unit after that
# shows whether the panel kept a written one; without such a reading the request is given up.
CONFIRM_AFTER: Final = 75
CONFIRM_TIMEOUT: Final = 300

# A reading this long after the direct write shows its effect. The margin covers whole-second times
# and a small difference between ebusd's clock and ours.
APPLIED_AFTER: Final = 5

# How many recent write errors diagnostics keep.
MAX_KEPT_ERRORS: Final = 10
