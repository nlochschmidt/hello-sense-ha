"""Constants for the Hello Sense integration."""

DOMAIN = "hello_sense"

CONF_AES_KEY = "aes_key"
CONF_CERTIFICATE = "certificate"
CONF_PRIVATE_KEY = "private_key"
CONF_TLS_PORT = "tls_port"
CONF_CLOCK_PORT = "clock_port"
CONF_PILL_ID = "pill_id"
# Learned from the first verified upload; later uploads must come from it.
CONF_DEVICE_ID = "device_id"

# Where the Sense's traffic arrives. Port 443 belongs to the splitter in front,
# and port 80 to the reverse proxy that forwards clock sync here.
DEFAULT_TLS_PORT = 9443
DEFAULT_CLOCK_PORT = 9080

# A pill the Sense relays that is not set up yet.
SOURCE_PILL = "pill"

# The subentry type of an alarm.
ALARM = "alarm"
