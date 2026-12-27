from __future__ import annotations

from datetime import timedelta
import aiohttp
import logging
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import CONF_TOKEN


class BRMeshCoordinator(DataUpdateCoordinator):
    def __init__(self, hass, url: str, token: str):
        self.url = url.rstrip("/")
        self.token = token
        self.session = aiohttp.ClientSession()
        super().__init__(hass, logging.getLogger(__name__), name="BRMesh", update_interval=timedelta(seconds=2))

    async def _async_update_data(self):
        try:
            headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
            async with self.session.get(f"{self.url}/api/status", headers=headers, timeout=5) as response:
                if response.status != 200:
                    raise UpdateFailed(f"BRMesh API returned HTTP {response.status}")
                return await response.json()
        except (aiohttp.ClientError, TimeoutError) as error:
            raise UpdateFailed(f"Unable to reach BRMesh add-on: {error}") from error

    def light(self, uid):
        return next((item for item in (self.data or {}).get("lights", []) if item["uid"] == uid), None)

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

    async def async_close(self):
        await self.session.close()
