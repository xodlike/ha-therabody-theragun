"""Constants for the Therabody Theragun integration."""

DOMAIN = "therabody_theragun"

CONF_ADDRESS = "address"
CONF_NAME = "name"
OPTION_AUTO_CONNECT = "auto_connect"

DEFAULT_NAME = "Theragun PRO Plus"
MANUFACTURER = "Therabody"
MODEL = "Theragun PRO Plus"

REQUEST_TIMEOUT = 5.0
# Motor speed and force change several times a second while running.
PUBLISH_INTERVAL = 1.0
RECONNECT_DELAY = 2.0
RETRY_BACKOFF_MIN = 5.0
RETRY_BACKOFF_MAX = 300.0
# A connection lasting this long resets the backoff for flaky links.
STABLE_CONNECTION = 60.0
# The gun does not switch itself off while connected (it does about 12 minutes
# after a disconnect), so release it after this long in standby and stay away
# until it has switched off.
IDLE_DISCONNECT = 180.0
