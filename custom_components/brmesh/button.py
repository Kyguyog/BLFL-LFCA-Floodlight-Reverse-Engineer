from homeassistant.components.button import ButtonEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from .const import DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([BRMeshScanButton(hass.data[DOMAIN][entry.entry_id])])


class BRMeshScanButton(CoordinatorEntity, ButtonEntity):
    _attr_name = "Scan for lights"
    _attr_unique_id = "brmesh_scan"
    _attr_icon = "mdi:magnify-scan"

    async def async_press(self):
        await self.coordinator.scan()
