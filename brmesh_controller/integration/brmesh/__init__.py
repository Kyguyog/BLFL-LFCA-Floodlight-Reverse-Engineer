from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .const import CONF_TOKEN, CONF_URL, DOMAIN, PLATFORMS
from .coordinator import BRMeshCoordinator


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = BRMeshCoordinator(hass, entry.data[CONF_URL], entry.data.get(CONF_TOKEN, ""), entry.entry_id)
    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception as error:
        await coordinator.async_close()
        raise ConfigEntryNotReady from error
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    coordinator = hass.data[DOMAIN].pop(entry.entry_id)
    await coordinator.async_close()
    return unloaded
