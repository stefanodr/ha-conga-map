"""Camera entity with the vacuum map."""
from __future__ import annotations

from homeassistant.components.camera import Camera
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_DEVICE_ID, DOMAIN
from .coordinator import CongaMapCoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([CongaMapCamera(entry.runtime_data)])


class CongaMapCamera(CoordinatorEntity[CongaMapCoordinator], Camera):
    _attr_has_entity_name = True
    _attr_name = None  # the entity takes the device name: camera.conga_map

    def __init__(self, coordinator: CongaMapCoordinator) -> None:
        CoordinatorEntity.__init__(self, coordinator)
        Camera.__init__(self)
        self.content_type = "image/png"
        device_id = coordinator.config_entry.data[CONF_DEVICE_ID]
        self._attr_unique_id = f"{device_id}_map"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_id)}, name="Conga Map", manufacturer="Cecotec"
        )
        self._seen = coordinator.data.record_id

    @property
    def available(self) -> bool:
        # Keep showing the last map even if Tuya is temporarily unreachable.
        return self.coordinator.data is not None

    async def async_camera_image(
        self, width: int | None = None, height: int | None = None
    ) -> bytes | None:
        return self.coordinator.data.image

    @property
    def extra_state_attributes(self) -> dict:
        snapshot = self.coordinator.data
        return {
            **snapshot.info,
            "map_id": snapshot.record_id,
            "map_downloaded": snapshot.updated.isoformat(),
            "rooms": snapshot.rooms,
            "last_update_ok": self.coordinator.last_update_success,
        }

    @callback
    def _handle_coordinator_update(self) -> None:
        if self.coordinator.data.record_id != self._seen:
            self._seen = self.coordinator.data.record_id
            self.async_update_token()  # makes the frontend reload the picture
        super()._handle_coordinator_update()
