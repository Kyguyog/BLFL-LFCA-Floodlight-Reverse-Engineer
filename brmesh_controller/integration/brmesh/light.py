from homeassistant.components.light import ColorMode, LightEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([BRMeshLight(coordinator, item["uid"]) for item in coordinator.data.get("lights", [])])
    coordinator.register_dynamic_entities("light", async_add_entities, lambda uid: BRMeshLight(coordinator, uid))


class BRMeshLight(CoordinatorEntity, LightEntity):
    # The controller supplies the complete display name (for example
    # "Light 0679"). Do not let HA prepend the device/UID to it.
    _attr_has_entity_name = False
    _attr_supported_color_modes = {ColorMode.RGB, ColorMode.WHITE}

    def __init__(self, coordinator, uid):
        super().__init__(coordinator)
        self.uid = uid
        self._attr_unique_id = f"brmesh_{uid}"
        self._is_on = False
        self._attr_brightness = 255
        self._attr_color_mode = ColorMode.WHITE

    @property
    def name(self):
        return self.coordinator.light(self.uid)["name"] if self.coordinator.light(self.uid) else self.uid

    @property
    def device_info(self):
        return {"identifiers": {(DOMAIN, self.uid)}, "name": self.name, "manufacturer": "BroadLink FastCon / BRMesh"}

    async def async_turn_on(self, **kwargs):
        payload = {"state": "ON"}
        self._is_on = True
        if "white" in kwargs:
            self._attr_brightness = kwargs["white"]
            self._attr_color_mode = ColorMode.WHITE
            payload["white"] = kwargs["white"]
        if "brightness" in kwargs:
            self._attr_brightness = kwargs["brightness"]
            if self._attr_color_mode == ColorMode.WHITE and "white" not in kwargs:
                payload["white"] = kwargs["brightness"]
            elif "white" not in kwargs:
                payload["brightness"] = kwargs["brightness"]
        if "rgb_color" in kwargs:
            r, g, b = kwargs["rgb_color"]; payload["color"] = {"r": r, "g": g, "b": b}
            self._attr_color_mode = ColorMode.RGB
        await self.coordinator.command(self.uid, payload)

    async def async_turn_off(self, **kwargs):
        self._is_on = False
        await self.coordinator.command(self.uid, {"state": "OFF"})

    @property
    def is_on(self):
        return self._is_on

    @property
    def available(self):
        return self.coordinator.light(self.uid) is not None and super().available

    def _handle_coordinator_update(self) -> None:
        item = self.coordinator.light(self.uid)
        if item is not None:
            self._is_on = item.get("state") == "on"
            if item.get("brightness") is not None:
                self._attr_brightness = item["brightness"]
            if item.get("color_mode") == "rgb":
                self._attr_color_mode = ColorMode.RGB
            elif item.get("color_mode") == "white":
                self._attr_color_mode = ColorMode.WHITE
        super()._handle_coordinator_update()

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.coordinator.register_entity(self.uid, self)

    async def async_will_remove_from_hass(self):
        self.coordinator.unregister_entity(self.uid, self)
        await super().async_will_remove_from_hass()
