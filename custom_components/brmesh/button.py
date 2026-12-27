from homeassistant.components.button import ButtonEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from .const import DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    entities = [BRMeshScanButton(coordinator)]
    entities.extend(BRMeshRemoveButton(coordinator, item["uid"]) for item in coordinator.data.get("lights", []))
    async_add_entities(entities)
    coordinator.register_dynamic_entities("remove_button", async_add_entities, lambda uid: BRMeshRemoveButton(coordinator, uid))


class BRMeshScanButton(CoordinatorEntity, ButtonEntity):
    _attr_name = "Scan for lights"
    _attr_unique_id = "brmesh_scan"
    _attr_icon = "mdi:magnify-scan"

    async def async_press(self):
        await self.coordinator.scan()


class BRMeshRemoveButton(CoordinatorEntity, ButtonEntity):
    _attr_icon = "mdi:delete-outline"

    def __init__(self, coordinator, uid):
        super().__init__(coordinator)
        self.uid = uid
        self._attr_unique_id = f"brmesh_remove_{uid}"

    @property
    def name(self):
        light = self.coordinator.light(self.uid)
        return f"Remove {light['name']}" if light else f"Remove {self.uid}"

    @property
    def device_info(self):
        light = self.coordinator.light(self.uid)
        return {"identifiers": {(DOMAIN, self.uid)}, "name": light["name"] if light else self.uid,
                "manufacturer": "BroadLink FastCon / BRMesh"}

    async def async_press(self):
        await self.coordinator.remove_light(self.uid)

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.coordinator.register_entity(self.uid, self)

    async def async_will_remove_from_hass(self):
        self.coordinator.unregister_entity(self.uid, self)
        await super().async_will_remove_from_hass()
