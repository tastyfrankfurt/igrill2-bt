"""Constants for the iGrill Bluetooth integration."""

DOMAIN = "igrill2_bt"

CONF_SCAN_INTERVAL = "scan_interval"
DEFAULT_NAME = "iGrill"
DEFAULT_SCAN_INTERVAL = 5  # seconds
MIN_SCAN_INTERVAL = 2
MAX_SCAN_INTERVAL = 60

# Names the iGrill family advertises with, e.g. "iGrill_V2", "iGrill_mini".
LOCAL_NAME_PREFIXES = ("igrill", "pulse")

# Range offered for probe targets, in whatever unit the iGrill is set to.
TARGET_MIN = 0
TARGET_MAX_C = 300
TARGET_MAX_F = 572
