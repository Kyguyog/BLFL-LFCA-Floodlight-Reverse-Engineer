import aiohttp
import voluptuous as vol
from homeassistant import config_entries

from .const import CONF_TOKEN, CONF_URL, DOMAIN


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input:
            url = user_input[CONF_URL].rstrip("/")
            headers = {"Authorization": f"Bearer {user_input.get(CONF_TOKEN, '')}"} if user_input.get(CONF_TOKEN) else {}
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.get(f"{url}/api/status", headers=headers, timeout=5) as response:
                        if response.status != 200:
                            raise aiohttp.ClientError()
                await self.async_set_unique_id(url)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title="BRMesh Floodlights", data={CONF_URL: url, CONF_TOKEN: user_input.get(CONF_TOKEN, "")})
            except (aiohttp.ClientError, TimeoutError):
                errors["base"] = "cannot_connect"
        schema = vol.Schema({vol.Required(CONF_URL, default="http://brmesh_controller:8099"): str, vol.Optional(CONF_TOKEN, default=""): str})
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)
