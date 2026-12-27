from __future__ import annotations

from datetime import timedelta
import aiohttp
import logging
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import CONF_TOKEN


class BRMeshCoordinator(DataUpdateCoordinator):
    def __init__(self, hass, url: str, token: str, entry_id: str):
        self.hass = hass
        self.url = url.rstrip("/")
        self.token = token
        self.entry_id = entry_id
        self.session = aiohttp.ClientSession()
        self._dynamic_adders = {}
        self._live_entities = {}
        super().__init__(hass, logging.getLogger(__name__), name="BRMesh", update_interval=timedelta(seconds=2))

    async def _async_update_data(self):
        try:
            headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
            async with self.session.get(f"{self.url}/api/status", headers=headers, timeout=5) as response:
                if response.status != 200:
                    raise UpdateFailed(f"BRMesh API returned HTTP {response.status}")
                data = await response.json()
                current = {item["uid"] for item in data.get("lights", [])}
                for kind, (known, adder, factory) in self._dynamic_adders.items():
                    # The controller can remove a light and later rediscover
                    # it with the same UID. Forget backend-removed UIDs or
                    # they will never be offered to Home Assistant again.
                    known.intersection_update(current)
                    new_uids = current - known
                    if new_uids:
                        adder([factory(uid) for uid in new_uids])
                        known.update(new_uids)
                return data
        except (aiohttp.ClientError, TimeoutError) as error:
            raise UpdateFailed(f"Unable to reach BRMesh add-on: {error}") from error

    def light(self, uid):
        return next((item for item in (self.data or {}).get("lights", []) if item["uid"] == uid), None)

    def register_dynamic_entities(self, kind, adder, factory):
        known = {item["uid"] for item in (self.data or {}).get("lights", [])}
        self._dynamic_adders[kind] = (known, adder, factory)

    def register_entity(self, uid, entity):
        self._live_entities.setdefault(uid, set()).add(entity)

    def unregister_entity(self, uid, entity):
        self._live_entities.get(uid, set()).discard(entity)

    async def command(self, uid, payload):
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        async with self.session.post(f"{self.url}/api/light/{uid}/command", json=payload, headers=headers, timeout=5) as response:
            if response.status not in (200, 202):
                raise UpdateFailed(f"BRMesh command returned HTTP {response.status}")
        await self.async_request_refresh()

    async def scan(self):
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        async with self.session.post(f"{self.url}/api/scan", headers=headers, timeout=5) as response:
            if response.status not in (200, 202):
                raise UpdateFailed(f"BRMesh scan returned HTTP {response.status}")

    async def remove_light(self, uid):
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        async with self.session.delete(f"{self.url}/api/light/{uid}", headers=headers, timeout=5) as response:
            if response.status != 200:
                raise UpdateFailed(f"BRMesh removal returned HTTP {response.status}")
        for known, _adder, _factory in self._dynamic_adders.values():
            known.discard(uid)
        await self.async_request_refresh()
        for entity in list(self._live_entities.pop(uid, set())):
            if entity.hass is not None:
                await entity.async_remove(force_remove=True)
        entity_registry = er.async_get(self.hass)
        for entity_entry in list(entity_registry.entities.values()):
            if entity_entry.config_entry_id == self.entry_id and entity_entry.unique_id in {
                f"brmesh_{uid}", f"brmesh_remove_{uid}"
            }:
                entity_registry.async_remove(entity_entry.entity_id)
        device_registry = dr.async_get(self.hass)
        device = next((item for item in device_registry.devices.values()
                       if ("brmesh", uid) in item.identifiers), None)
        if device is not None:
            device_registry.async_remove_device(device.id)

    async def async_close(self):
        await self.session.close()
