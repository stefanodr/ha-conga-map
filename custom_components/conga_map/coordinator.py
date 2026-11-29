"""Poll Tuya for the newest saved map."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import TuyaAuthError, TuyaError, TuyaExpiredError, TuyaMapApi
from .const import CONF_ROOM_NAMES, CONF_SHOW_PATH, DOMAIN, UPDATE_INTERVAL
from .map_data import MapData, MapError, decode, parse_extend, render

_LOGGER = logging.getLogger(__name__)


@dataclass
class MapSnapshot:
    record_id: int
    image: bytes
    rooms: dict[int, str]
    info: dict
    updated: datetime


def _build(blob: bytes, names: dict, show_path: bool) -> tuple[MapData, bytes]:
    data = decode(blob)
    return data, render(data, names, show_path)


class CongaMapCoordinator(DataUpdateCoordinator[MapSnapshot]):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, api: TuyaMapApi) -> None:
        super().__init__(
            hass, _LOGGER, config_entry=entry, name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self.api = api

    async def _async_update_data(self) -> MapSnapshot:
        try:
            record = await self.api.latest_record()
            if record is None:
                raise UpdateFailed("Tuya has no saved map for this device")
            if self.data and self.data.record_id == record["id"]:
                return self.data
            blob = await self.api.download(record["id"])
            names = dict(self.config_entry.options.get(CONF_ROOM_NAMES, {}))
            show_path = self.config_entry.options.get(CONF_SHOW_PATH, True)
            data, image = await self.hass.async_add_executor_job(
                _build, blob, names, show_path
            )
        except TuyaAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except TuyaExpiredError as err:
            raise UpdateFailed(
                "Tuya IoT Core subscription expired: extend it on the Tuya platform"
            ) from err
        except (TuyaError, MapError) as err:
            raise UpdateFailed(str(err)) from err
        rooms = {i: names.get(str(i)) or n for i, n in data.rooms.items()}
        return MapSnapshot(
            record["id"], image, rooms,
            parse_extend(record.get("extend", "")), dt_util.utcnow(),
        )
