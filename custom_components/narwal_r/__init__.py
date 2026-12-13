"""Narwal Flow Robot Vacuum integration for Home Assistant."""

from __future__ import annotations

import logging
from typing import TypeAlias

import voluptuous as vol

from homeassistant.components import vacuum
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import ConfigEntryNotReady, HomeAssistantError, ServiceValidationError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.helpers.typing import ConfigType

from .cloud import (
    CONF_CONNECTION_TYPE,
    CONNECTION_CLOUD,
    CloudAuthError,
    CloudError,
    NarwalCloudClient,
    NarwalCloudConnection,
)
from .const import CONF_MODEL, CONF_PRODUCT_KEY, DOMAIN, PLATFORMS
from .coordinator import NarwalCoordinator
from .narwal_client import NarwalConnectionError
from .narwal_client.const import ROOM_CLEAN_MODES, ROOM_CLEAN_WATER_LEVELS
from .presets import async_get_preset_store

_LOGGER = logging.getLogger(__name__)

NarwalConfigEntry: TypeAlias = ConfigEntry[NarwalCoordinator]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the distinct local and cloud actions."""
    def get_cloud_entry(entry_id: str) -> ConfigEntry[NarwalCloudConnection]:
        entry = hass.config_entries.async_get_entry(entry_id)
        if (
            entry is None
            or entry.domain != DOMAIN
            or entry.data.get(CONF_CONNECTION_TYPE) != CONNECTION_CLOUD
            or entry.state is not ConfigEntryState.LOADED
        ):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="cloud_connection_required"
            )
        return entry

    async def read_cloud_schedules(call: ServiceCall) -> dict:
        entry = get_cloud_entry(call.data["config_entry_id"])
        try:
            schedules = await entry.runtime_data.async_read(hass.config.time_zone)
        except CloudAuthError as err:
            entry.async_start_reauth(hass)
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="cloud_login_again"
            ) from err
        except CloudError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="cloud_schedules_unavailable"
            ) from err
        return {"source": "cloud", "schedules": schedules}

    async def import_cloud_presets(call: ServiceCall) -> dict:
        entry = get_cloud_entry(call.data["config_entry_id"])
        if entry.data["region"] != "cn":
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="cloud_presets_region"
            )
        try:
            rows = await entry.runtime_data.async_quick_tasks()
        except CloudAuthError as err:
            entry.async_start_reauth(hass)
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="cloud_login_again"
            ) from err
        except CloudError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="cloud_presets_unavailable"
            ) from err
        return await async_get_preset_store(hass).async_import(
            rows, entry.data["device_id"], entry.data["product_key"],
        )

    async_register_admin_service(
        hass, DOMAIN, "read_cloud_schedules", read_cloud_schedules,
        schema=vol.Schema({vol.Required("config_entry_id"): cv.string}),
        supports_response=SupportsResponse.ONLY,
    )
    async_register_admin_service(
        hass, DOMAIN, "import_cloud_presets", import_cloud_presets,
        schema=vol.Schema({vol.Required("config_entry_id"): cv.string}),
        supports_response=SupportsResponse.OPTIONAL,
    )
    if not hasattr(vacuum, "Segment"):
        return True

    from homeassistant.helpers.service import async_register_platform_entity_service

    async_register_platform_entity_service(
        hass, DOMAIN, "run_imported_preset", entity_domain="vacuum",
        func="async_run_imported_preset", schema={vol.Required("preset_id"): cv.string},
    )

    async_register_platform_entity_service(
        hass,
        DOMAIN,
        "clean_preset",
        entity_domain="vacuum",
        func="async_clean_preset",
        schema={
            vol.Required("areas"): vol.All(cv.ensure_list, [cv.string], vol.Length(min=1)),
            vol.Optional("mode", default="sweep_and_mop"): vol.In(ROOM_CLEAN_MODES),
            vol.Optional("water_level", default="normal"): vol.In(ROOM_CLEAN_WATER_LEVELS),
            vol.Optional("passes", default=1): vol.All(vol.In((1, 2, 3)), vol.Coerce(int)),
        },
    )
    return True


async def async_migrate_entry(hass: HomeAssistant, config_entry: ConfigEntry) -> bool:
    """Migrate old config entries to version 2 (add product_key)."""
    if config_entry.version < 2:
        _LOGGER.info(
            "Migrating Narwal config entry from version %d to 2",
            config_entry.version,
        )
        new_data = {**config_entry.data}
        if CONF_PRODUCT_KEY not in new_data:
            new_data[CONF_PRODUCT_KEY] = "QoEsI5qYXO"
        if CONF_MODEL not in new_data:
            new_data[CONF_MODEL] = "Narwal Flow"
        hass.config_entries.async_update_entry(
            config_entry, data=new_data, version=2,
        )
        _LOGGER.info("Migration complete: product_key=%s", new_data[CONF_PRODUCT_KEY])
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Narwal from a config entry."""
    if entry.data.get(CONF_CONNECTION_TYPE) == CONNECTION_CLOUD:
        client = NarwalCloudClient(
            async_get_clientsession(hass), entry.data["region"], entry.data.get("refresh_token", ""),
            access_token=entry.data.get("access_token", ""),
            account_uuid=entry.data.get("account_uuid", ""),
        )
        entry.runtime_data = NarwalCloudConnection(hass, client, entry)
        return True

    coordinator = NarwalCoordinator(hass, entry)
    try:
        await coordinator.async_setup()
    except NarwalConnectionError as err:
        raise ConfigEntryNotReady(
            f"Cannot connect to Narwal vacuum at {entry.data['host']}: {err}"
        ) from err

    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    if entry.data.get(CONF_CONNECTION_TYPE) == CONNECTION_CLOUD:
        return True

    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    if unload_ok:
        await entry.runtime_data.async_shutdown()

    return unload_ok
