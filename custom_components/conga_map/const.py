"""Constants for Conga Map."""
from datetime import timedelta

DOMAIN = "conga_map"
CONF_ACCESS_ID = "access_id"
CONF_ACCESS_SECRET = "access_secret"
CONF_DEVICE_ID = "device_id"
CONF_REGION = "region"
CONF_SHOW_PATH = "show_path"
CONF_ROOM_NAMES = "room_names"

REGIONS = {
    "eu": "https://openapi.tuyaeu.com",
    "eu_west": "https://openapi-weaz.tuyaeu.com",
    "us": "https://openapi.tuyaus.com",
    "us_east": "https://openapi-ueaz.tuyaus.com",
    "cn": "https://openapi.tuyacn.com",
    "in": "https://openapi.tuyain.com",
}

# Every poll counts against the Tuya project quota: do not lower without reason.
UPDATE_INTERVAL = timedelta(minutes=10)
